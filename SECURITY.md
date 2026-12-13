# Security Policy

## Reporting a vulnerability

Please **do not open a public issue** for security vulnerabilities. Report them privately through GitHub:

- [Report a vulnerability privately](https://github.com/Cassiiopeia/ProKaTalk/security/advisories/new)

Including the following helps us confirm the report faster:

- The command you ran and the ProKaTalk version (`pro-katalk --version`)
- Your OS and KakaoTalk version
- Steps to reproduce and the expected impact

## Supported versions

Only the most recently released version receives security fixes.

## Scope

ProKaTalk reads a local, encrypted chat database and drives the KakaoTalk desktop app. Reports in these areas are especially welcome:

- Anything that sends, uploads or logs chat content, keys, account identifiers or device identifiers
- Files the tool writes with permissions wider than the owner (cache, aliases, exports, saved account id)
- Sending to a different chat than the one requested
- On Windows: typing into the wrong window or field, and captures, exports or downloads left behind
- Command injection through chat names, message text or file paths

## What this tool never does

- It never sends chat content, keys or identifiers over the network.
- It never prints the derived database key or the account id; `doctor` reports only whether they could be found.
- It opens the database read-only.
