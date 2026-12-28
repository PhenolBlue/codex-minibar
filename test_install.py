"""Exercise deployment in a private Programs/Startup tree, without starting the UI."""
from pathlib import Path
import shutil
import subprocess
import tempfile

if __name__ == "__main__":
    src = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="状态条 test ") as tmp:
        root = Path(tmp)
        folder = root/"Programs/CodexMiniBar"
        folder.mkdir(parents=True)
        (root/"Startup").mkdir()
        for name in ("Worker.cs","Bar.cs","stats.py","test_stats.py"):
            shutil.copyfile(src/name, root/name)
        for name in ("install.ps1","uninstall.ps1"):
            script=(src/name).read_text(encoding="utf8")
            script=script.replace("[Environment]::GetFolderPath($folder)", "(Join-Path $PSScriptRoot $folder)")
            script=script.replace("$env:LOCALAPPDATA", "$PSScriptRoot")
            assert "GetFolderPath" not in script and "LOCALAPPDATA" not in script
            (root/name).write_text(script, encoding="utf-8-sig")

        def run(name,*args, fail=False):
            p=subprocess.run(["powershell.exe","-NoProfile","-File",root/name,*args],
                             cwd=root, capture_output=True, timeout=45)
            if bool(p.returncode)!=fail:
                raise RuntimeError((p.stdout,p.stderr))

        startup=root/"Startup/Codex MiniBar.lnk"
        menu=root/"Programs/Codex MiniBar.lnk"
        run("uninstall.ps1")
        run("install.ps1","-NoStart")
        assert startup.exists() and menu.exists() and (folder/"minibar.install").exists()
        run("install.ps1","-NoStart","-NoAutoStart")
        assert not startup.exists() and menu.exists()
        run("uninstall.ps1")
        assert not menu.exists() and not folder.exists()
        folder.mkdir()
        unrelated=folder/"unrelated"
        unrelated.write_text("keep")
        run("install.ps1","-NoStart",fail=True)
        assert unrelated.read_text()=="keep" and not startup.exists()
        print("PASS empty directory, install, opt-out, uninstall, foreign directory")
