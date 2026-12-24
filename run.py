import subprocess
import sys
import os

def run():
    print("Starting Flask application...")
    os.environ["FLASK_APP"] = "main.py"
    os.environ["FLASK_ENV"] = "development"
    subprocess.run([sys.executable, "-m", "flask", "run"])

if __name__ == "__main__":
    run()
