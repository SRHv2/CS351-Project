import argparse
from src.data import acquire

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    print(acquire(refresh=parser.parse_args().refresh))
