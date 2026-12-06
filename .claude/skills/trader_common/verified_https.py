"""HTTPS client helper that never disables certificate verification."""

import os
import ssl
import sys
import urllib.request


def ssl_context():
    """Use configured trust first; fall back only to macOS' existing system CA bundle."""
    paths = ssl.get_default_verify_paths()
    explicit = os.environ.get(paths.openssl_cafile_env) or os.environ.get(paths.openssl_capath_env)
    configured = explicit or (
        (paths.cafile and os.path.isfile(paths.cafile))
        or (paths.capath and os.path.isdir(paths.capath))
        or (paths.openssl_cafile and os.path.isfile(paths.openssl_cafile))
        or (paths.openssl_capath and os.path.isdir(paths.openssl_capath))
    )
    if configured:
        return ssl.create_default_context()
    if sys.platform == "darwin" and os.path.isfile("/etc/ssl/cert.pem"):
        return ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    return ssl.create_default_context()


def urlopen(request, timeout=30):
    """Open HTTPS using a validating context; callers should restrict their hosts."""
    return urllib.request.urlopen(request, timeout=timeout, context=ssl_context())
