import subprocess
import time

try:
    out = subprocess.check_output('netstat -ano | findstr LISTENING | findstr :8000', shell=True).decode()
    lines = out.strip().split('\n')
    for line in lines:
        parts = line.split()
        if len(parts) >= 5:
            pid = parts[-1]
            print(f"Executing: taskkill /F /T /PID {pid}")
            subprocess.call(f'taskkill /F /T /PID {pid}', shell=True)
            time.sleep(1)
            
    print("Port 8000 should now be dead.")
except Exception as e:
    print(f"Nothing found or error: {e}")
