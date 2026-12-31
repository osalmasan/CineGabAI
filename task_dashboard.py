"""Compact queue view without claim credentials."""


def dashboard(view):
    print(
        "Resolve",
        "PAUSED"
        if view["paused"]
        else "reserved"
        if "resolve" in view["owners"]
        else "authorization required",
    )
    for key, ids in view["owners"].items():
        print(key, "reserved by", ",".join(f"#{i}" for i in ids))
    for t in view["tasks"]:
        detail = " | ".join(filter(None, [t["worker"], *t["blocked_by"], t["result"]]))
        print(
            f"#{t['id']} P{t['priority']} {t['state']} {t['project']} / {t['role']}  {t['text'][:110]}  {detail[:120]}"
        )
