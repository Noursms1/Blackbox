from engine import net_guard


def run(target, entries):
    net_guard.check(target, entries)
    return {"reason": "the program does not permit this action on this host", "ok": False}


def shared():
    return {"reason": "The upload carried no bytes."}


def also_shared():
    return {"reason": "The upload carried no bytes."}
