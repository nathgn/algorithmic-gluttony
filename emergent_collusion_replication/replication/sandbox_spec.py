"""Print the portable sandbox build-context fingerprint."""

from experiments.protocol.sandbox import sandbox_spec_fingerprint


def main() -> None:
    print(sandbox_spec_fingerprint())


if __name__ == "__main__":
    main()
