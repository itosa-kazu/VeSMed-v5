//! VeSMed V6 原生计算铁核（Rust + PyO3 + Rayon 多核并行，Weight-Space Neural Grey-Box 版）。
//!
//! 职责：
//! 1. `integrate_bathtubs_batch`: 精确零阶保持一阶生理浴缸递推 C[k] = alpha * C[k-1] + (1 - alpha) * S[k]，
//!    使用 Rayon 在候选网格维度 G 上无锁并行，零内存别名风险。
//! 2. `score_block_batch`: 预分解逆 Cholesky 矩阵下的批量联合高斯对数似然与自由度均方残差。
//! 3. `eval_mlp_batch`: 通用多层感知机（MLP 权重矩阵 W, b）多核并行前向推理算子（支持 relu / tanh / softplus），
//!    不在 Rust 内核写死任何特定生理公式，完全由 JSON 权重盒驱动。

use numpy::{IntoPyArray, PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::prelude::*;
use pyo3::types::PyList;
use rayon::prelude::*;
use std::f64::consts::PI;

#[inline]
pub fn exact_zoh_single_row(s: &[f64], dt_h: f64, half_life_h: f64, c0: f64, out: &mut [f64]) {
    if s.is_empty() {
        return;
    }
    let hl = half_life_h.max(1e-6);
    let alpha = 0.5_f64.powf(dt_h / hl);
    let one_minus_alpha = 1.0 - alpha;
    out[0] = c0;
    let mut prev = c0;
    for k in 1..s.len() {
        let cur = alpha * prev + one_minus_alpha * s[k];
        out[k] = cur;
        prev = cur;
    }
}

/// 批量一阶浴缸积分：target_steady shape (G, T) -> out shape (G, T)，在 G 维多核并行。
#[pyfunction]
fn integrate_bathtubs_batch<'py>(
    py: Python<'py>,
    target_steady: PyReadonlyArray2<'py, f64>,
    dt_h: f64,
    half_life_h: f64,
) -> Bound<'py, PyArray2<f64>> {
    let arr = target_steady.as_array();
    let (g_len, t_len) = (arr.shape()[0], arr.shape()[1]);
    let s_flat: Vec<f64> = arr.iter().copied().collect();
    let mut out_flat = vec![0.0_f64; g_len * t_len];

    if t_len > 0 {
        out_flat
            .par_chunks_mut(t_len)
            .enumerate()
            .for_each(|(g, out_row)| {
                let s_row = &s_flat[g * t_len..(g + 1) * t_len];
                exact_zoh_single_row(s_row, dt_h, half_life_h, s_row[0], out_row);
            });
    }

    let out_2d = numpy::ndarray::Array2::from_shape_vec((g_len, t_len), out_flat)
        .expect("shape (G, T) matches buffer length");
    out_2d.into_pyarray_bound(py)
}

/// 批量联合高斯块打分：y_vec (M,), mu_batch (G, M), inv_chol (M, M), logdet -> (logpdf (G,), z2_per_df (G,))
#[pyfunction]
fn score_block_batch<'py>(
    py: Python<'py>,
    y_vec: PyReadonlyArray1<'py, f64>,
    mu_batch: PyReadonlyArray2<'py, f64>,
    inv_chol: PyReadonlyArray2<'py, f64>,
    logdet: f64,
) -> (Bound<'py, PyArray1<f64>>, Bound<'py, PyArray1<f64>>) {
    let y = y_vec.as_array();
    let mu = mu_batch.as_array();
    let l_inv = inv_chol.as_array();

    let m = y.len();
    let g_len = mu.shape()[0];
    let log2pi = (2.0 * PI).ln();
    let m_f = (m.max(1)) as f64;

    let y_slice: Vec<f64> = y.iter().copied().collect();
    let mu_flat: Vec<f64> = mu.iter().copied().collect();
    let linv_flat: Vec<f64> = l_inv.iter().copied().collect();

    let results: Vec<(f64, f64)> = (0..g_len)
        .into_par_iter()
        .map(|g| {
            let mu_row = &mu_flat[g * m..(g + 1) * m];
            let mut quad = 0.0_f64;
            for i in 0..m {
                let mut w_i = 0.0_f64;
                let row_off = i * m;
                for j in 0..=i {
                    w_i += linv_flat[row_off + j] * (y_slice[j] - mu_row[j]);
                }
                quad += w_i * w_i;
            }
            let logpdf = -0.5 * ((m as f64) * log2pi + logdet + quad);
            (logpdf, quad / m_f)
        })
        .collect();

    let mut logpdfs = Vec::with_capacity(g_len);
    let mut z2s = Vec::with_capacity(g_len);
    for (lp, z2) in results {
        logpdfs.push(lp);
        z2s.push(z2);
    }

    (
        numpy::ndarray::Array1::from_vec(logpdfs).into_pyarray_bound(py),
        numpy::ndarray::Array1::from_vec(z2s).into_pyarray_bound(py),
    )
}

/// 通用 JSON 神经网络权重盒多核前向计算：x shape (N, n_in) -> out shape (N, n_out)。
#[pyfunction]
fn eval_mlp_batch<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    weights_list: &Bound<'py, PyList>,
    biases_list: &Bound<'py, PyList>,
    activation: &str,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let x_arr = x.as_array();
    let (n_rows, n_in) = (x_arr.shape()[0], x_arr.shape()[1]);
    let x_flat: Vec<f64> = x_arr.iter().copied().collect();

    let n_layers = weights_list.len();
    let mut layers_w: Vec<(usize, usize, Vec<f64>)> = Vec::with_capacity(n_layers);
    let mut layers_b: Vec<Vec<f64>> = Vec::with_capacity(n_layers);

    for i in 0..n_layers {
        let w_py: PyReadonlyArray2<'py, f64> = weights_list.get_item(i)?.extract()?;
        let b_py: PyReadonlyArray1<'py, f64> = biases_list.get_item(i)?.extract()?;
        let w_a = w_py.as_array();
        let b_a = b_py.as_array();
        layers_w.push((w_a.shape()[0], w_a.shape()[1], w_a.iter().copied().collect()));
        layers_b.push(b_a.iter().copied().collect());
    }

    let n_out = layers_w.last().map(|t| t.0).unwrap_or(0);
    let act_code = match activation {
        "tanh" => 1_u8,
        "softplus" => 2_u8,
        _ => 0_u8, // relu
    };

    let mut out_flat = vec![0.0_f64; n_rows * n_out];
    out_flat
        .par_chunks_mut(n_out.max(1))
        .enumerate()
        .for_each(|(r, out_row)| {
            let mut cur: Vec<f64> = x_flat[r * n_in..(r + 1) * n_in].to_vec();
            for l_idx in 0..n_layers {
                let (out_dim, in_dim, ref w_vec) = layers_w[l_idx];
                let ref b_vec = layers_b[l_idx];
                let mut nxt = vec![0.0_f64; out_dim];
                let is_last = l_idx + 1 == n_layers;
                for o in 0..out_dim {
                    let mut acc = b_vec[o];
                    let off = o * in_dim;
                    for j in 0..in_dim {
                        acc += w_vec[off + j] * cur[j];
                    }
                    if !is_last {
                        acc = match act_code {
                            1 => acc.tanh(),
                            2 => (1.0 + acc.clamp(-40.0, 40.0).exp()).ln().max(acc.max(0.0)),
                            _ => acc.max(0.0),
                        };
                    }
                    nxt[o] = acc;
                }
                cur = nxt;
            }
            if n_out > 0 {
                out_row.copy_from_slice(&cur);
            }
        });

    let out_2d = numpy::ndarray::Array2::from_shape_vec((n_rows, n_out), out_flat)
        .expect("shape (N, n_out) matches buffer length");
    Ok(out_2d.into_pyarray_bound(py))
}

#[pymodule]
fn vesmed_v6_rust(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(integrate_bathtubs_batch, m)?)?;
    m.add_function(wrap_pyfunction!(score_block_batch, m)?)?;
    m.add_function(wrap_pyfunction!(eval_mlp_batch, m)?)?;
    Ok(())
}
