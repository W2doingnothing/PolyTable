"""Check staged or CI patches without printing credential material."""
import argparse
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args])


args = argparse.ArgumentParser()
args.add_argument("--ci",action="store_true")
args.add_argument("--base",default="")
opt=args.parse_args()
if git("ls-files","-ci","--exclude-standard","-z"):
    raise SystemExit("Ignored files tracked. Inspect the index before continuing.")
forbidden=re.compile(rb"(?i)(?:\bsk-[\w-]{14,}|\bgh[pousr]_\w{20,}|github_pat_\w{20,}|"
                     rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|[A-Z]:[\\/]+Users[\\/]+[^\\/\s]+[\\/])")
if opt.ci:
    if opt.base and opt.base.strip("0"):
        if not re.fullmatch("[a-fA-F0-9]{40}",opt.base):
            raise SystemExit("Invalid CI base")
        scope=["diff",opt.base,"HEAD"]
    else:
        scope=["show","--format=","--root","HEAD"]
    identities=git("log","-1","--format=%ae%n%ce").splitlines()
else:
    scope=["diff","--cached"]
    identities=[git("var",f"GIT_{role}_IDENT").split(b"<")[-1].split(b">")[0]
                for role in ("AUTHOR","COMMITTER")]
if any(not addr.endswith(b"@users.noreply.github.com") for addr in identities):
    raise SystemExit("Review author and committer; configure GitHub noreply addresses.")
diff=git(*scope,"--no-color","--no-ext-diff","--no-textconv","--no-renames","-U0")
if any(line.startswith(b"+") and forbidden.search(line) for line in diff.splitlines()):
    raise SystemExit("Potential secret or local profile path detected. Review locally.")
if any(line.startswith(b"Binary files ") for line in diff.splitlines()):
    raise SystemExit("Review unexpected binary changes before committing.")
print("Repository hygiene OK")
