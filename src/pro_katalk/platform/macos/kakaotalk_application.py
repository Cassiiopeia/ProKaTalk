"""The running KakaoTalk app: find its process and main window without taking the front."""

import subprocess

import AppKit

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import application_element, read_attribute, wait_until
from pro_katalk.platform.macos.kakaotalk_locations import KAKAOTALK_BUNDLE_IDENTIFIER

WINDOW_WAIT_SECONDS = 5.0


def running_kakaotalk():
    applications = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(KAKAOTALK_BUNDLE_IDENTIFIER)
    if not applications:
        raise ProKaTalkError("app_not_running", "KakaoTalk is not running", ["Open KakaoTalk, log in, then run again"])
    return applications[0]


def find_main_window(running_application):
    """The main window, reopened if it was closed; None when it does not appear."""
    application = application_element(running_application.processIdentifier())

    def find():
        windows = read_attribute(application, "AXWindows") or []
        return next((w for w in windows if read_attribute(w, "AXIdentifier") == screen_elements.MAIN_WINDOW), None)

    # `open` brings back a closed main window as a Dock click does; -g keeps it in the background
    subprocess.run(["open", "-g", "-b", KAKAOTALK_BUNDLE_IDENTIFIER], check=False)
    return wait_until(find, WINDOW_WAIT_SECONDS)
