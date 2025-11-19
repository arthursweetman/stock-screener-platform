import os
import sys
import json
import traceback

from app import entry  # Uses the existing entry() to run the update logic


def main() -> int:
	try:
		result = entry()
		print(json.dumps({"status": "success", "result": result}))
		return 0
	except Exception as exc:
		if os.getenv("INCLUDE_TRACEBACK", "").lower() in ("1", "true", "yes", "y"):
			traceback.print_exc()
		print(json.dumps({"status": "error", "error": str(exc)}))
		return 1


if __name__ == "__main__":
	sys.exit(main())


