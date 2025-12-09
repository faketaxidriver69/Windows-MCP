import atomacos
import subprocess
import time

# 1. Open Outlook using subprocess
# Adjust the path if your Outlook is in a different location
subprocess.Popen(["open", "-a", "Microsoft Outlook"])
time.sleep(5)  # Wait for Outlook to launch completely

# 2. Connect to Outlook via atomacos
try:
    outlook_app = atomacos.getAppRefByName("Microsoft Outlook")
except Exception as e:
    print("Failed to get Outlook app:", e)
    exit(1)

# 3. Access the front window
try:
    front_window = outlook_app.windows()[0]  # First window
except IndexError:
    print("No windows found in Outlook")
    exit(1)

# 4. Recursive function to print all accessibility elements
def print_elements(element, level=0):
    indent = "  " * level
    try:
        print(f"{indent}- {element.AXRole}: {element.AXTitle if hasattr(element, 'AXTitle') else ''}")
    except Exception:
        pass  # Skip elements that fail
    try:
        for child in element.AXChildren:
            print_elements(child, level + 1)
    except Exception:
        pass  # Some elements might not have AXChildren

# 5. Start printing all elements
print_elements(front_window)

# Optional: you can store elements in a list or dict for further processing
