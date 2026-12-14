# pro-katalk

Agent-friendly CLI to read and send in the KakaoTalk desktop app on macOS and Windows.

```
npm install -g pro-katalk
pro-katalk doctor
```

This package is a small launcher for the [Python package](https://pypi.org/project/pro-katalk/). The first run creates a private Python environment under `~/.pro-katalk/npm-runtime/` (or `PRO_KATALK_HOME`) and installs the same version from PyPI; later runs start right away.

You need Node 18+ and Python 3.10+. On macOS also run `brew install sqlcipher`.

Documentation, safety rules and source: https://github.com/Cassiiopeia/ProKaTalk
