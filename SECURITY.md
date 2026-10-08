# Security policy

## Reporting a vulnerability

Do not disclose credentials, access tokens, proxy URLs, or private download
links in a public issue. For a suspected security vulnerability, use GitHub's
private vulnerability reporting for this repository when available. If it is
not available, open a minimal issue titled `Security contact requested` and
do not include exploit details.

## Supported versions

Only the latest published release and the `main` branch receive security
fixes. Older releases may contain outdated third-party dependencies.

## Local data

The application stores configuration, the download journal, logs, and the
Yandex Music token in the platform data directory. Treat that directory as
private and do not attach it to bug reports. Use the built-in diagnostic
report instead; it intentionally excludes tokens and proxy values.
