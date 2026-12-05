"""Linkook: deep URL discovery across platforms — subprocess wrapper."""
from __future__ import annotations
import asyncio
import os
import shutil
import tempfile
from collectors.base import BaseCollector
from core.models import CollectorResult, InvestigationTarget, ProfileHit


def _parse_linkook_txt(content: str, username: str) -> list[ProfileHit]:
    hits = []
    for block in content.strip().split("\n\n"):
        info: dict[str, str] = {}
        linked: list[str] = []
        in_linked = False
        for line in block.strip().splitlines():
            line = line.strip()
            if line.startswith("Linked Accounts:"):
                in_linked = True
                continue
            if in_linked and line.startswith("- "):
                linked.append(line[2:])
                continue
            if ": " in line:
                k, _, v = line.partition(": ")
                info[k.strip()] = v.strip()
        if info.get("Status") == "FOUND" and "Site" in info and "Profile URL" in info:
            ids = {"linked_accounts": ", ".join(linked)} if linked else {}
            hits.append(ProfileHit(
                platform=info["Site"],
                url=info["Profile URL"],
                username=username,
                exists=True,
                metadata={"ids": ids} if ids else {},
            ))
    return hits


class LinkookCollector(BaseCollector):
    name = "linkook"
    requires_username = True

    @classmethod
    def available(cls) -> bool:
        return shutil.which("linkook") is not None

    async def _collect(self, target: InvestigationTarget, result: CollectorResult) -> None:
        username = target.username
        with tempfile.TemporaryDirectory() as tmpdir:
            proc = await asyncio.create_subprocess_exec(
                "linkook", username, "--output", tmpdir, "--no-color", "--scan-all",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                await asyncio.wait_for(proc.communicate(), timeout=120)
            finally:
                # Timeout or cancellation: don't leave linkook running.
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()

            txt_file = os.path.join(tmpdir, f"{username}.txt")
            if not os.path.exists(txt_file):
                return

            with open(txt_file) as f:
                content = f.read()

        for hit in _parse_linkook_txt(content, username):
            result.profile_hits.append(hit)
