"""Compatibility rules as pure functions over a {slot: specs} dict.

Each rule returns a human reason string when it is *violated*, or None when it passes
or doesn't apply (specs absent). Rules guard on the presence of every field they need,
so a partial build (some slots unfilled / under-specified) is never falsely rejected —
it just isn't constrained yet. Slot keys are categories: cpu, mb, gpu, ram, ssd, psu,
case, cooler."""

_FORM = {"itx": 1, "matx": 2, "atx": 3}  # a case fits any board of equal-or-smaller form


def _has(d, *keys):
    return d and all(d.get(k) not in (None, "") for k in keys)


def cpu_mb_socket(p):
    cpu, mb = p.get("cpu"), p.get("mb")
    if _has(cpu, "socket") and _has(mb, "socket") and cpu["socket"] != mb["socket"]:
        return f"CPU socket {cpu['socket']} != MB socket {mb['socket']}"


def cpu_ram_ddr(p):
    cpu, ram = p.get("cpu"), p.get("ram")
    if _has(cpu, "ddr") and _has(ram, "ddr") and cpu["ddr"] != ram["ddr"]:
        return f"CPU wants {cpu['ddr']} but RAM is {ram['ddr']}"


def mb_ram_ddr(p):
    mb, ram = p.get("mb"), p.get("ram")
    if _has(mb, "ddr") and _has(ram, "ddr") and mb["ddr"] != ram["ddr"]:
        return f"MB supports {mb['ddr']} but RAM is {ram['ddr']}"


def mb_case_form(p):
    mb, case = p.get("mb"), p.get("case")
    if _has(mb, "form") and _has(case, "form"):
        if _FORM.get(mb["form"], 9) > _FORM.get(case["form"], 0):
            return f"MB {mb['form']} too large for {case['form']} case"


def cooler_cpu_socket(p):
    cooler, cpu = p.get("cooler"), p.get("cpu")
    if _has(cooler, "sockets") and _has(cpu, "socket") and cpu["socket"] not in cooler["sockets"]:
        return f"Cooler doesn't list socket {cpu['socket']}"


def cooler_cpu_tdp(p):
    cooler, cpu = p.get("cooler"), p.get("cpu")
    if _has(cooler, "tdp") and _has(cpu, "tdp") and cooler["tdp"] < cpu["tdp"]:
        return f"Cooler rated {cooler['tdp']}W < CPU {cpu['tdp']}W"


def cooler_case_height(p):
    cooler, case = p.get("cooler"), p.get("case")
    if _has(cooler, "height_mm") and _has(case, "cooler_max_mm"):
        if cooler["height_mm"] > case["cooler_max_mm"]:
            return f"Cooler {cooler['height_mm']}mm > case clearance {case['cooler_max_mm']}mm"


def gpu_case_length(p):
    gpu, case = p.get("gpu"), p.get("case")
    if _has(gpu, "length_mm") and _has(case, "gpu_max_mm"):
        if gpu["length_mm"] > case["gpu_max_mm"]:
            return f"GPU {gpu['length_mm']}mm > case clearance {case['gpu_max_mm']}mm"


def psu_power(p):
    """PSU wattage must cover CPU+GPU TDP with ~50% headroom."""
    psu = p.get("psu")
    if not _has(psu, "watt"):
        return
    draw = sum(p[s]["tdp"] for s in ("cpu", "gpu") if _has(p.get(s), "tdp"))
    if draw and psu["watt"] < draw * 1.5:
        return f"PSU {psu['watt']}W < {draw}W draw + headroom"


def psu_case_form(p):
    psu, case = p.get("psu"), p.get("case")
    if _has(psu, "form") and _has(case, "psu_form") and psu["form"] != case["psu_form"]:
        return f"PSU {psu['form']} doesn't fit {case['psu_form']} bay"


RULES = [cpu_mb_socket, cpu_ram_ddr, mb_ram_ddr, mb_case_form, cooler_cpu_socket,
         cooler_cpu_tdp, cooler_case_height, gpu_case_length, psu_power, psu_case_form]


def violations(picks):
    """-> list of reason strings for every rule violated by this (partial) build."""
    return [r for r in (rule(picks) for rule in RULES) if r]
