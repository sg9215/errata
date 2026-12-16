import argparse
import os


def run_audit(path):
    """Audit a directory of invoices."""
    return 0


def format_report(results):
    """Render results as text."""
    return "\n".join(str(r) for r in results)


def main():
    p = argparse.ArgumentParser(prog="invoice")
    p.add_argument("--out", "-o", default="-")
    p.add_argument("--home", default=os.environ.get("INVOICE_HOME", "."))
    p.add_argument("--strict", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("scan")
    sub.add_parser("export")
    p.parse_args()


if __name__ == "__main__":
    main()
