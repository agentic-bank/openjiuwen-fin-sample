(module
  ;; calculate_dti: (income, debt, payment) -> (debt + payment) / income
  (func $calculate_dti (param $income f64) (param $debt f64) (param $payment f64) (result f64)
    (f64.div
      (f64.add (local.get $debt) (local.get $payment))
      (local.get $income)))
  (export "calculate_dti" (func $calculate_dti))

  ;; is_above_50: returns 1 if dti > 0.5, else 0
  (func $is_above_50 (param $income f64) (param $debt f64) (param $payment f64) (result i32)
    (if (result i32)
      (f64.gt
        (f64.div
          (f64.add (local.get $debt) (local.get $payment))
          (local.get $income))
        (f64.const 0.5))
      (then (i32.const 1))
      (else (i32.const 0))))
  (export "is_above_50" (func $is_above_50))
)
