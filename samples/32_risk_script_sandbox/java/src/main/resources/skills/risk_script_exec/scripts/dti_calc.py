#!/usr/bin/env python3
"""Deterministic Debt-to-Income (DTI) ratio calculator.

Inputs (passed as JSON via stdin or command-line arguments):
  --income         Monthly income (CNY)
  --existing-debt  Existing monthly debt payments (CNY)
  --new-payment    New loan monthly payment (CNY)

Output: JSON with the following fields:
  monthly_income              Monthly income (CNY)
  existing_monthly_debt       Existing monthly debt (CNY)
  new_monthly_payment         New loan monthly payment (CNY)
  total_monthly_debt_service  Total monthly debt (CNY)
  debt_service_ratio          DTI ratio (percentage, 2 decimals)
  raw_ratio                   Unrounded DTI ratio
  above_50_percent            Whether raw ratio > 50%
"""
from __future__ import annotations

import argparse
import json
import sys


def calculate(monthly_income: float, existing_monthly_debt: float, new_monthly_payment: float) -> dict:
    total_monthly_debt_service = existing_monthly_debt + new_monthly_payment
    raw_ratio = total_monthly_debt_service / monthly_income
    return {
        "monthly_income": monthly_income,
        "existing_monthly_debt": existing_monthly_debt,
        "new_monthly_payment": new_monthly_payment,
        "total_monthly_debt_service": total_monthly_debt_service,
        "debt_service_ratio": round(raw_ratio * 100, 2),
        "raw_ratio": raw_ratio,
        "above_50_percent": raw_ratio > 0.5,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dti_calc.py", description="Calculate DTI ratio.")
    parser.add_argument("--income", type=float, required=True, help="Monthly income (CNY)")
    parser.add_argument("--existing-debt", type=float, required=True, help="Existing monthly debt (CNY)")
    parser.add_argument("--new-payment", type=float, required=True, help="New loan monthly payment (CNY)")
    args = parser.parse_args(argv)
    if args.income <= 0:
        parser.error("--income must be > 0")
    if args.existing_debt < 0:
        parser.error("--existing-debt must be >= 0")
    if args.new_payment < 0:
        parser.error("--new-payment must be >= 0")
    result = calculate(args.income, args.existing_debt, args.new_payment)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
