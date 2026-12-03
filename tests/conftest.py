import os
import tempfile

# Importing api.main creates the default app; keep its database out of the project folder.
os.environ.setdefault("BANDIT_DB", os.path.join(tempfile.mkdtemp(), "shop.db"))
