"""Registers the native messaging host with Chrome/Edge on Windows."""

import json
import os
import sys
import winreg

NATIVE_HOST_NAME = 'com.neurotab.os'
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def get_manifest():
    python_path = sys.executable
    run_script = os.path.join(SCRIPT_DIR, 'run.py')

    return {
        'name': NATIVE_HOST_NAME,
        'description': 'NeuroTab OS native messaging host',
        'path': os.path.join(SCRIPT_DIR, 'native_host.bat'),
        'type': 'stdio',
        'allowed_origins': [
            # Replace with your actual extension ID after loading it
            'chrome-extension://YOUR_EXTENSION_ID_HERE/',
        ],
    }


def create_batch_file():
    """Create a .bat wrapper that Chrome will execute."""
    python_path = sys.executable
    run_script = os.path.join(SCRIPT_DIR, 'run.py')
    bat_path = os.path.join(SCRIPT_DIR, 'native_host.bat')

    with open(bat_path, 'w') as f:
        f.write(f'@echo off\n"{python_path}" "{run_script}" --native-messaging\n')

    return bat_path


def install_chrome():
    manifest = get_manifest()
    manifest_path = os.path.join(SCRIPT_DIR, f'{NATIVE_HOST_NAME}.json')

    create_batch_file()

    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=2)

    # Register in Windows registry for Chrome
    key_path = f'Software\\Google\\Chrome\\NativeMessagingHosts\\{NATIVE_HOST_NAME}'
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path)
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, manifest_path)
        winreg.CloseKey(key)
        print(f'Registered for Chrome: {key_path}')
    except Exception as e:
        print(f'Chrome registration failed: {e}')

    # Also register for Edge
    edge_key_path = f'Software\\Microsoft\\Edge\\NativeMessagingHosts\\{NATIVE_HOST_NAME}'
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, edge_key_path)
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, manifest_path)
        winreg.CloseKey(key)
        print(f'Registered for Edge: {edge_key_path}')
    except Exception as e:
        print(f'Edge registration failed: {e}')

    print(f'\nManifest written to: {manifest_path}')
    print(f'\nIMPORTANT: Update "allowed_origins" in {manifest_path}')
    print('with your actual extension ID after loading it in Chrome.')


if __name__ == '__main__':
    install_chrome()
