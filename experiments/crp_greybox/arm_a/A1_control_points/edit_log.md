# A1_control_points edit log

每条改动一个 json 块，由 arm_a/loop.py 的 append_edit_log 追加；字段：round, form (control_points | nn), box, target, before, after, reason, logged_at；换形时另有 form_change_reason。

