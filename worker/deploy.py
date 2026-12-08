"""Deploy the configured Worker or set its secrets from environment variables."""

import argparse
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
SECRETS = {
    "IP_SALT": "OLB_IP_SALT",
    "JOB_TOKEN": "OLB_JOB_TOKEN",
    "ADMIN_TOKEN": "OLB_ADMIN_TOKEN",
    "GATE_KEY": "OLB_GATE_KEY",
}


def require(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} in the environment")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("deploy", "secrets"), nargs="?", default="deploy")
    args = parser.parse_args()
    cloudflare = {name: require(name) for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")}
    env = {**os.environ, "WRANGLER_SEND_METRICS": "false"}
    wrangler = HERE / "node_modules" / ".bin" / "wrangler"
    if args.action == "secrets":
        values = {key: require(name) for key, name in SECRETS.items()}
        for key, value in values.items():
            result = subprocess.run([wrangler, "secret", "put", key], cwd=HERE, env=env,
                                    input=value, text=True, capture_output=True)
            if result.returncode:
                raise SystemExit(f"Could not set Worker secret {key}")
    else:
        result = subprocess.run([wrangler, "deploy"], cwd=HERE, env=env, text=True, capture_output=True)
        output = result.stdout + result.stderr
        for value in cloudflare.values():
            output = output.replace(value, "<hidden>")
        print(output[-1500:])
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
