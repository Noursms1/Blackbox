def check(name, entries):
    if name not in entries:
        raise PermissionError("%r is not in this run scope, so the request was not sent" % name)
