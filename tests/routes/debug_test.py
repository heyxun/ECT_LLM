#!/usr/bin/env python3
"""Debug test script to check what's happening with manual_api_test.py"""

import sys
import os

print("=== Debug Info ===")
print(f"Python version: {sys.version}")
print(f"Current working directory: {os.getcwd()}")
print(f"Python path: {sys.path[:3]}...")

# Test basic imports
print("\n=== Testing Imports ===")
try:
    import requests
    print("✅ requests imported")
except ImportError as e:
    print(f"❌ requests import failed: {e}")

try:
    import json
    print("✅ json imported")
except ImportError as e:
    print(f"❌ json import failed: {e}")

# Test if manual_api_test.py exists and can be read
print("\n=== Checking manual_api_test.py ===")
if os.path.exists("manual_api_test.py"):
    print("✅ manual_api_test.py exists")
    try:
        with open("manual_api_test.py", "r") as f:
            content = f.read()
            print(f"✅ File readable, size: {len(content)} bytes")
            print("First few lines:")
            for i, line in enumerate(content.split('\n')[:5]):
                print(f"  {i+1}: {line}")
    except Exception as e:
        print(f"❌ Error reading file: {e}")
else:
    print("❌ manual_api_test.py not found")

print("\n=== Testing manual_api_test.py execution ===")
try:
    # Try to execute just the import part
    print("Attempting to import and run the test function...")

    # Add current directory to Python path
    sys.path.insert(0, os.getcwd())

    # Import the test function
    from manual_api_test import test_api_endpoints

    print("✅ test_api_endpoints function imported successfully")
    print("Now running the test...")

    # Run the test
    result = test_api_endpoints()
    print(f"✅ Test completed with result: {result}")

except Exception as e:
    print(f"❌ Error during test execution: {e}")
    import traceback
    traceback.print_exc()

print("\n=== Debug Complete ===")