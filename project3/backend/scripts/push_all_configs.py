#!/usr/bin/env python3
"""
Push All Configs - Batch push all service configurations to Central Hub
Usage: python scripts/push_all_configs.py [--overwrite]
"""
import asyncio
import argparse
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.config_manager import ConfigManager


# All service configs to push
SERVICE_CONFIGS = [
    ('dukascopy-historical-downloader', 'services/dukascopy-historical.yaml'),
    ('polygon-historical-downloader', 'services/polygon-historical.yaml'),
    ('polygon-live-collector', 'services/polygon-live.yaml'),
    ('external-data-collector', 'services/external-data-collector.yaml'),
]


async def push_single_config(
    manager: ConfigManager,
    service_name: str,
    config_file: str,
    overwrite: bool
) -> bool:
    """Push a single service config"""
    try:
        print()
        print(f"📤 Processing: {service_name}")
        print(f"   Config file: {config_file}")

        # Load YAML config
        config = await manager.load_yaml_config(config_file)

        # Push to Central Hub
        success = await manager.push_to_central_hub(
            service_name=service_name,
            config=config,
            overwrite=overwrite
        )

        if success:
            print(f"✅ Success: {service_name}")
        else:
            print(f"❌ Failed: {service_name}")

        return success

    except Exception as e:
        print(f"❌ Error processing {service_name}: {e}")
        return False


async def main():
    parser = argparse.ArgumentParser(
        description='Batch push all service configurations to Central Hub'
    )
    parser.add_argument(
        '--overwrite',
        action='store_true',
        help='Overwrite existing configurations'
    )
    parser.add_argument(
        '--central-hub-url',
        default='http://localhost:7000',
        help='Central Hub API URL (default: http://localhost:7000)'
    )

    args = parser.parse_args()

    print("=" * 80)
    print("BATCH CONFIG PUSH TOOL - Push All Configs to Central Hub")
    print("=" * 80)
    print(f"Services: {len(SERVICE_CONFIGS)}")
    print(f"Central Hub: {args.central_hub_url}")
    print(f"Overwrite: {args.overwrite}")
    print("=" * 80)

    # Initialize config manager
    manager = ConfigManager(central_hub_url=args.central_hub_url)

    results = []

    try:
        # Push all configs
        for service_name, config_file in SERVICE_CONFIGS:
            success = await push_single_config(
                manager,
                service_name,
                config_file,
                args.overwrite
            )
            results.append((service_name, success))

        # Print summary
        print()
        print("=" * 80)
        print("BATCH PUSH SUMMARY")
        print("=" * 80)

        successful = [name for name, success in results if success]
        failed = [name for name, success in results if not success]

        print(f"✅ Successful: {len(successful)}/{len(results)}")
        for name in successful:
            print(f"   - {name}")

        if failed:
            print()
            print(f"❌ Failed: {len(failed)}/{len(results)}")
            for name in failed:
                print(f"   - {name}")

        print()
        print("=" * 80)

        if len(successful) == len(results):
            print("✅ ALL CONFIGS PUSHED SUCCESSFULLY")
            print()
            print("Next steps:")
            print("  1. Restart all data-ingestion services")
            print("  2. Check service logs for config loading")
            print("  3. Verify operational behavior")
            print("=" * 80)
            return 0
        else:
            print("⚠️  SOME CONFIGS FAILED TO PUSH")
            print("Please check the error messages above")
            print("=" * 80)
            return 1

    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        await manager.close()


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
