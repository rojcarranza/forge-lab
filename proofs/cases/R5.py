"""Replays on the shipped scripts the orders that break R5 in a broken spec."""

from host import fresh_host, registry, run_agent


def infos(host):
    return sorted(str(p.relative_to(host.home)) for p in host.home.rglob("*_cluster_info.yml"))


def expect(what, found, wanted):
    if found != wanted:
        raise SystemExit(f"{what}: found {found}, not {wanted}")


SHARED = ["registry/lab_cluster_info.yml"]

with fresh_host() as host:
    # Bamboo's two checkouts meet in one registry through the pointer the agent leaves.
    run_agent.seed_registry_pointer(
        host.home / ".forgelab" / "registry_dir", str(host.home / "registry")
    )
    during = []
    host.on_verify = lambda: during.append(infos(host))

    # The order TLC prints for the broken setup: provision, install, register without a pass.
    host.verify_passes = False
    expect("provision with a failed verify", host.provision("prov", "lab"), False)
    expect("info after a failed verify", infos(host), [])
    expect("deprovision after a failed verify", host.deprovision("deprov", "lab"), True)

    host.verify_passes = True
    expect("provision", host.provision("prov", "lab"), True)
    expect("info while verify ran", during, [[], []])
    expect("info after verify passed", infos(host), SHARED)
    expect("registry the scripts used", registry.path("lab").parent, host.home / "registry")

    # The order that breaks a registry kept in each checkout.
    expect("deprovision", host.deprovision("deprov", "lab"), True)
    expect("info after deprovision", infos(host), [])
    expect("second deprovision", host.deprovision("deprov", "lab"), True)

print("R5 holds on the shipped scripts")
