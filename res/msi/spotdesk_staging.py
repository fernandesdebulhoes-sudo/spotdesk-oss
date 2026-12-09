#!/usr/bin/env python3
"""Generate a per-user STAGING MSI using WiX v4, without native custom actions.

The payload is the verified upstream-derived client. No services, drivers,
firewall changes, autorun, credential storage, or application launch.
The original upstream attribution and license remain in the payload.
"""
import argparse
import hashlib
import pathlib
import uuid
import xml.etree.ElementTree as ET

NS = "http://wixtoolset.org/schemas/v4/wxs"
ET.register_namespace("", NS)
def node(parent, name, **attrs):
    return ET.SubElement(parent, "{%s}%s" % (NS, name), attrs)

def ident(prefix, value):
    return prefix + hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("payload", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()
    payload = args.payload.resolve(strict=True)
    files = sorted(p for p in payload.rglob("*") if p.is_file())
    required = ("SpotDesk.exe", "librustdesk.dll", "LICENCE", "BUILD-SOURCE.txt")
    if not all((payload / name).is_file() for name in required):
        raise SystemExit("Required payload files missing")
    if any(p.is_symlink() for p in payload.rglob("*")):
        raise SystemExit("Symlink in payload")
    root = ET.Element("{%s}Wix" % NS)
    product = node(root, "Package", Name="SpotDesk V1.0 STAGING",
                   Manufacturer="Spotfor (based on RustDesk)", Version="1.0.0",
                   UpgradeCode="8E96655A-358D-5CDC-AB55-8B58922F2021", Scope="perUser")
    node(product, "MajorUpgrade", DowngradeErrorMessage="A newer SpotDesk STAGING version is already installed.")
    node(product, "MediaTemplate", EmbedCab="yes")
    local = node(product, "StandardDirectory", Id="LocalAppDataFolder")
    base = node(local, "Directory", Id="INSTALLFOLDER", Name="SpotDesk-MSI-STAGING")
    dirs = {".": base}
    components = []
    for path in files:
        relative = path.relative_to(payload)
        rel = relative.as_posix()
        parent = "."
        for part in relative.parts[:-1]:
            current = part if parent == "." else parent + "/" + part
            if current not in dirs:
                dirs[current] = node(dirs[parent], "Directory", Id=ident("D", current), Name=part)
            parent = current
        cid = ident("C", rel)
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "spotdesk-staging-msi-v1/" + rel))
        comp = node(dirs[parent], "Component", Id=cid, Guid=guid)
        node(comp, "File", Id=ident("F", rel), Source=str(path), Name=path.name)
        node(comp, "RegistryValue", Root="HKCU", Key=r"Software\Spotfor\SpotDesk-MSI-STAGING\Components",
             Name=cid, Value="1", Type="integer", KeyPath="yes")
        components.append(cid)
    # Explicit cleanup for per-user profile directories (MSI ICE64).
    for rel, directory in sorted(dirs.items()):
        cid = ident("DC", rel)
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "spotdesk-staging-msi-v1/dir/" + rel))
        comp = node(directory, "Component", Id=cid, Guid=guid)
        node(comp, "RemoveFolder", Id=ident("RF", rel), On="uninstall")
        node(comp, "RegistryValue", Root="HKCU", Key=r"Software\Spotfor\SpotDesk-MSI-STAGING\Components",
             Name=cid, Value="1", Type="integer", KeyPath="yes")
        components.append(cid)
    feature = node(product, "Feature", Id="SpotDeskClient", Title="SpotDesk STAGING client", Level="1")
    for cid in components:
        node(feature, "ComponentRef", Id=cid)
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(args.output, encoding="utf-8", xml_declaration=True)
    print("MSI_PAYLOAD_FILES=" + str(len(files)))

if __name__ == "__main__":
    main()
