"""Quick-start setup script."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    base = Path(__file__).parent

    # 1. Copy .env.example → .env if not present
    env_file = base / ".env"
    env_example = base / ".env.example"
    if not env_file.exists() and env_example.exists():
        shutil.copy(env_example, env_file)
        print("✅ Created .env from .env.example — please fill in your API keys.")
    else:
        print("✓  .env already exists.")

    # 2. Install requirements
    print("\n📦 Installing Python dependencies...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])

    # 3. Install Playwright browsers
    print("\n🎭 Installing Playwright browsers (chromium)...")
    try:
        subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
    except Exception as e:
        print(f"⚠️  Playwright install failed (optional): {e}")

    # 4. Create output directories
    for d in ["output/cvs", "output/reports", ".sessions"]:
        (base / d).mkdir(parents=True, exist_ok=True)
    print("✅ Output directories created.")

    # 5. Initialise DB
    print("\n🗄️  Initialising database...")
    try:
        import sys; sys.path.insert(0, str(base))
        from core.database import init_db
        init_db()
        print("✅ Database initialised (job_agent.db).")
    except Exception as e:
        print(f"⚠️  DB init failed: {e}")

    print("\n" + "=" * 60)
    print("🚀 Setup complete!")
    print("=" * 60)
    print("\nNext steps:")
    print("  1. Edit .env — add your ANTHROPIC_API_KEY")
    print("  2. Edit core/profile_data.py — add YOUR skills, projects, rates")
    print("  3. Run a demo:")
    print("       python main.py demo")
    print("  4. Run a full cycle:")
    print("       python main.py run")
    print("\nSee ARCHITECTURE.md for full documentation.\n")


if __name__ == "__main__":
    main()
