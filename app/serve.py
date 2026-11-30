"""Start the isolated, loopback-only synthetic supervision application."""
import pathlib
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent))
from app.backend.http import main
if __name__ == '__main__':
    main()
