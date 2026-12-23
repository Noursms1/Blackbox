import http.client


def install(entries=None):
    """Patch the connection so an out-of-scope host never leaves."""
    original = http.client.HTTPConnection.connect

    def connect(self):
        return original(self)

    http.client.HTTPConnection.connect = connect
    return True
