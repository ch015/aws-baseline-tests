"""Measure `abt scan account` on a larger emulated account (v0.3 throughput).

    uv run python scripts/account-scale.py [--users 200] [--sgs 300] [--buckets 100] [--keys 50]

Starts a throwaway Moto server on 127.0.0.1, creates the resources with plain boto3
(fake credentials, loopback endpoint only), then runs the real CLI
(`abt scan account --endpoint-url ... --yes`) and prints wall time and the number of
results. Emulator timings say little about AWS API latency or throttling; they show
how abt's own work grows with the account size.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import boto3

from abt.backends import MotoPypi


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=200)
    ap.add_argument("--roles", type=int, default=100)
    ap.add_argument("--sgs", type=int, default=300)
    ap.add_argument("--buckets", type=int, default=100)
    ap.add_argument("--keys", type=int, default=50)
    args = ap.parse_args()
    moto = MotoPypi()
    moto.start()
    try:
        kw = dict(endpoint_url=moto.endpoint, region_name="us-east-1", aws_access_key_id="testing",
                  aws_secret_access_key="testing")
        iam, ec2, s3, kms = (boto3.client(s, **kw) for s in ("iam", "ec2", "s3", "kms"))
        t0 = time.monotonic()
        trust = json.dumps({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "sts:AssumeRole",
                                                                     "Principal": {"Service": "ec2.amazonaws.com"}}]})
        for i in range(args.users):
            iam.create_user(UserName=f"u{i:04d}")
            if i % 2:
                iam.attach_user_policy(UserName=f"u{i:04d}", PolicyArn="arn:aws:iam::aws:policy/ReadOnlyAccess")
        for i in range(args.roles):
            iam.create_role(RoleName=f"r{i:04d}", AssumeRolePolicyDocument=trust)
            iam.put_role_policy(RoleName=f"r{i:04d}", PolicyName="p", PolicyDocument=json.dumps(
                {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "s3:GetObject", "Resource": "*"}]}))
        vpc = ec2.create_vpc(CidrBlock="10.50.0.0/16")["Vpc"]["VpcId"]
        for i in range(args.sgs):
            g = ec2.create_security_group(GroupName=f"g{i:04d}", Description="scale", VpcId=vpc)["GroupId"]
            port = 22 if i % 10 == 0 else 443
            ec2.authorize_security_group_ingress(GroupId=g, IpPermissions=[{
                "IpProtocol": "tcp", "FromPort": port, "ToPort": port, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}])
        for i in range(args.buckets):
            s3.create_bucket(Bucket=f"abt-scale-{i:04d}")
        for _ in range(args.keys):
            kms.create_key()
        seeded = time.monotonic() - t0
        with tempfile.TemporaryDirectory() as out:
            t1 = time.monotonic()
            proc = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "account", "--endpoint-url", moto.endpoint,
                                   "--region", "us-east-1", "--yes", "--out", out, "--stdout", "none"],
                                  capture_output=True, text=True, timeout=7200)
            wall = time.monotonic() - t1
            doc = json.loads((Path(out) / "findings.json").read_text())
        slow = sorted(doc["stats"]["per_check_s"].items(), key=lambda kv: -kv[1])[:5]
        print(json.dumps({"users": args.users, "roles": args.roles, "security_groups": args.sgs,
                          "buckets": args.buckets, "kms_keys": args.keys, "seed_s": round(seeded, 1),
                          "scan_wall_s": round(wall, 1), "exit": proc.returncode, "summary": doc["summary"],
                          "slowest_checks_s": slow}, indent=1))
    finally:
        moto.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
