from PySide6.QtWidgets import QApplication


def main() -> None:
    app = QApplication(["logscope-ci-check", "-platform", "offscreen"])
    if app.platformName() != "offscreen":
        raise RuntimeError(f"expected the offscreen Qt platform, got {app.platformName()!r}")
    print("Qt runtime smoke check passed")


if __name__ == "__main__":
    main()
