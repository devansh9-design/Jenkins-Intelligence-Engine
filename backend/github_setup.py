import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()

GITHUB_USERNAME = os.getenv("GITHUB_USERNAME")
GITHUB_PAT = os.getenv("GITHUB_PAT")
NGROK_URL = os.getenv("NGROK_URL")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
GITHUB_REPOS_DIR = os.path.join(BASE_DIR, "github_repos")

if not GITHUB_USERNAME or "your_github_username" in GITHUB_USERNAME:
    print("Please update GITHUB_USERNAME in .env with your real GitHub username.")
    sys.exit(1)

if not GITHUB_PAT or "your_github_personal_access_token_here" in GITHUB_PAT:
    print("Please update GITHUB_PAT in .env with your real GitHub PAT.")
    sys.exit(1)

if NGROK_URL and not WEBHOOK_SECRET:
    print("Please set WEBHOOK_SECRET in .env; the backend rejects unsigned GitHub webhooks.")
    sys.exit(1)

WEBHOOK_URL = None
if NGROK_URL and "your-ngrok-subdomain" not in NGROK_URL:
    NGROK_URL = NGROK_URL.rstrip("/")
    WEBHOOK_URL = f"{NGROK_URL}/api/v1/webhooks/github"

REPOS = {
    "Repo1": ["main", "develop", "feature/repo1-ci"],
    "Repo2": ["main", "develop", "feature/repo2-ci"],
    "Repo3": ["main", "develop", "feature/repo3-ci"],
}

GITHUB_API_URL = "https://api.github.com"
HEADERS = {
    "Authorization": f"token {GITHUB_PAT}",
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "Jenkins-Sim-Setup-Script",
}


def make_github_request(method, endpoint, data=None):
    url = f"{GITHUB_API_URL}{endpoint}"
    req_data = json.dumps(data).encode("utf-8") if data else None
    req = urllib.request.Request(url, data=req_data, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            return json.loads(response.read().decode()) if response.length else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        if e.code == 422:
            return {"error": "already_exists", "message": body}
        if e.code == 404:
            return {"error": "not_found", "message": body}
        print(f"GitHub API error: {e.code} {e.reason} - {body}")
        return {"error": "api_error"}
    except (OSError, ValueError) as e:  # URLError/timeouts are OSError; bad JSON is ValueError
        print(f"Connection error: {e}")
        return {"error": "connection_error"}


def run_cmd(cmd, cwd=None):
    result = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        print(f"Command failed: {cmd}\n{result.stderr.strip()}")
    return result


def setup_github():
    print(f"Starting real GitHub integration setup for user: {GITHUB_USERNAME}")
    if WEBHOOK_URL:
        print(f"Target webhook URL: {WEBHOOK_URL}\n")
    else:
        print("No real NGROK_URL configured yet. Repositories and branches will be created,")
        print("but webhook setup will be skipped until you provide a public URL.\n")

    os.makedirs(GITHUB_REPOS_DIR, exist_ok=True)

    for repo_name, branches in REPOS.items():
        print("=" * 50)
        print(f"Processing repository: {repo_name}")
        print("=" * 50)

        print("  [1/4] Verifying repository on GitHub...")
        res = make_github_request("GET", f"/repos/{GITHUB_USERNAME}/{repo_name}")
        if not res.get("error"):
            print(f"  Repository '{repo_name}' already exists on GitHub.")
        elif res.get("error") == "not_found":
            print(f"  Repository '{repo_name}' was not found. Creating it...")
            res = make_github_request("POST", "/user/repos", {"name": repo_name, "private": False})
            if res.get("error") == "already_exists":
                print(f"  Repository '{repo_name}' already exists on GitHub.")
            elif res.get("error"):
                print(f"  Failed to create repo '{repo_name}'. Skipping.")
                continue
            else:
                print(f"  Created repository '{repo_name}'.")
        elif res.get("error"):
            print(f"  Failed to access repo '{repo_name}'. Skipping.")
            continue

        print("  [2/4] Setting up local git repository...")
        repo_dir = os.path.join(GITHUB_REPOS_DIR, repo_name)
        os.makedirs(repo_dir, exist_ok=True)

        run_cmd("git init", cwd=repo_dir)
        run_cmd(f"git config user.name \"{GITHUB_USERNAME}\"", cwd=repo_dir)
        run_cmd(f"git config user.email \"{GITHUB_USERNAME}@users.noreply.github.com\"", cwd=repo_dir)

        remote_url = f"https://{GITHUB_USERNAME}:{GITHUB_PAT}@github.com/{GITHUB_USERNAME}/{repo_name}.git"
        remotes = run_cmd("git remote", cwd=repo_dir).stdout
        if "origin" in remotes:
            run_cmd(f"git remote set-url origin {remote_url}", cwd=repo_dir)
        else:
            run_cmd(f"git remote add origin {remote_url}", cwd=repo_dir)

        print(f"  [3/4] Creating and pushing branches: {branches}...")
        main_branch = branches[0]

        readme_path = os.path.join(repo_dir, "README.md")
        if not os.path.exists(readme_path):
            with open(readme_path, "w", encoding="utf-8") as f:
                f.write(f"# {repo_name}\nSimulated repo for Jenkins Engine.\n")
            run_cmd("git add README.md", cwd=repo_dir)
            run_cmd("git commit -m \"Initial commit\"", cwd=repo_dir)

        run_cmd(f"git checkout -B {main_branch}", cwd=repo_dir)
        run_cmd(f"git push -u origin {main_branch}", cwd=repo_dir)

        for branch in branches[1:]:
            run_cmd(f"git checkout -B \"{branch}\" {main_branch}", cwd=repo_dir)
            run_cmd(f"git push -u origin \"{branch}\"", cwd=repo_dir)

        run_cmd(f"git checkout {main_branch}", cwd=repo_dir)
        print("  All branches created and pushed to GitHub.")

        print("  [4/4] Configuring webhook on GitHub...")
        if not WEBHOOK_URL:
            print("  Skipping webhook setup because NGROK_URL is not configured.")
        else:
            webhook_data = {
                "name": "web",
                "active": True,
                "events": ["push"],
                "config": {
                    "url": WEBHOOK_URL,
                    "content_type": "json",
                    "insecure_ssl": "0",
                    "secret": WEBHOOK_SECRET,
                },
            }
            res = make_github_request("POST", f"/repos/{GITHUB_USERNAME}/{repo_name}/hooks", webhook_data)
            if res.get("error") == "already_exists":
                print("  Webhook already exists for this repository.")
            elif res.get("error"):
                print("  Webhook creation returned an error. It may already exist or lack permissions.")
            else:
                print("  Webhook configured.")

        print()

    print("Real GitHub integration setup complete.")
    if WEBHOOK_URL:
        print("Repositories, branches, and webhooks are configured.")
    else:
        print("Repositories and branches are configured.")
        print("Add a real NGROK_URL later and rerun this script to attach webhooks.")


if __name__ == "__main__":
    setup_github()
