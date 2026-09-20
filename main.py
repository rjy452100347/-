import sys


def main():
    from monitor.paths import init_logging
    init_logging()
    try:
        if "--recording-self-test" in sys.argv:
            sys.argv.remove("--recording-self-test")
            from tools.recording_smoke import main as recording_self_test
            return recording_self_test()
        if "--capture-self-test" in sys.argv:
            sys.argv.remove("--capture-self-test")
            from tools.capture_smoke import main as capture_self_test
            return capture_self_test()
        from monitor.ui import run
        return run()
    except Exception:
        import logging
        import traceback
        logging.exception("Application startup failed")
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "启动失败，请查看 %LOCALAPPDATA%\\LieDetectorMonitor\\monitor.log\n\n" + traceback.format_exc(),
                                             "画面预警工具", 0x10)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
