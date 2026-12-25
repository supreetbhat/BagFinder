"""Create a clerk account. The password is typed in hidden and never shown.

Run: uv run python scripts/add_clerk.py katharina@bagfinder.example "Köln Hbf"
"""

import sys
from getpass import getpass

from bagfinder import database
from bagfinder.web import data_folder

if len(sys.argv) != 3:
    sys.exit(__doc__)
password = getpass("Choose a password (at least 8 characters): ")
if getpass("Type it again: ") != password:
    sys.exit("The two passwords are different. Nothing was saved, please try again.")
db = database.connect(data_folder() / "bagfinder.db")
try:
    database.add_clerk(db, sys.argv[1], password, sys.argv[2])
except ValueError as error:
    sys.exit(str(error))
print(f"Created {sys.argv[1]} at {sys.argv[2]}")
