from datetime import datetime, timedelta

print("Test 2 - ", datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"), (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59Z"))