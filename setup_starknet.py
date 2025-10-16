#!/usr/bin/env python3
"""
Starknet Payment Configuration Helper
Quick setup script for Starknet payment integration
"""

import os
from pathlib import Path


def main():
    print("🌟 Starknet Payment Configuration Helper")
    print("=" * 50)
    print()

    # Check for .env file
    env_path = Path(".env")

    if not env_path.exists():
        print("❌ .env file not found!")
        print()
        print("Please create a .env file first with your existing configuration.")
        return

    # Read existing .env
    with open(env_path, "r") as f:
        env_content = f.read()

    # Check what's already configured
    has_rpc = "STARKNET_RPC_URL" in env_content
    has_address = "STARKNET_PAYMENT_ADDRESS" in env_content
    has_network = "STARKNET_NETWORK" in env_content

    print("📋 Current Configuration:")
    print(f"  STARKNET_RPC_URL: {'✅ Configured' if has_rpc else '❌ Missing'}")
    print(
        f"  STARKNET_PAYMENT_ADDRESS: {'✅ Configured' if has_address else '❌ Missing'}"
    )
    print(f"  STARKNET_NETWORK: {'✅ Configured' if has_network else '❌ Missing'}")
    print()

    if has_rpc and has_address and has_network:
        print("✅ All Starknet variables are already configured!")
        print()
        print("Current values in .env:")
        for line in env_content.split("\n"):
            if line.startswith("STARKNET_"):
                print(f"  {line}")
        print()
        print("⚠️  Make sure STARKNET_PAYMENT_ADDRESS is your real wallet address!")
        return

    # Add missing configuration
    print("📝 Adding missing Starknet configuration...")

    additions = []
    if not env_content.endswith("\n"):
        additions.append("")

    additions.append("# Starknet Payment Configuration")

    if not has_rpc:
        additions.append("STARKNET_RPC_URL=https://starknet-mainnet.public.blastapi.io")

    if not has_address:
        # Use a placeholder that's clearly a test address
        additions.append(
            "STARKNET_PAYMENT_ADDRESS=0x0742D13D6D30A045B1C11205CFFA465F3E2E99A6"
        )
        additions.append(
            "# ⚠️  REPLACE ABOVE ADDRESS WITH YOUR REAL STARKNET WALLET ADDRESS!"
        )

    if not has_network:
        additions.append("STARKNET_NETWORK=mainnet")

    additions.append("")

    # Write to .env
    with open(env_path, "a") as f:
        f.write("\n".join(additions))

    print("✅ Configuration added to .env!")
    print()
    print("=" * 50)
    print("📖 NEXT STEPS:")
    print("=" * 50)
    print()
    print("1️⃣  Get a Starknet Wallet:")
    print("   • Install Argent X: https://www.argent.xyz/argent-x/")
    print("   • OR Install Braavos: https://braavos.app/")
    print()
    print("2️⃣  Copy Your Wallet Address:")
    print("   • Open your wallet extension")
    print("   • Copy your address (starts with 0x)")
    print("   • Should look like: 0x1234567890abcdef...")
    print()
    print("3️⃣  Update .env File:")
    print("   • Open .env in your editor")
    print("   • Find: STARKNET_PAYMENT_ADDRESS=0x...")
    print("   • Replace with your real address")
    print()
    print("4️⃣  Restart Your Bot:")
    print("   • Stop the bot (Ctrl+C)")
    print("   • Run: python bot.py")
    print()
    print("💡 For Testing on Testnet (Recommended):")
    print("   • Get testnet tokens: https://faucet.goerli.starknet.io")
    print("   • Change in .env:")
    print("     STARKNET_RPC_URL=https://starknet-sepolia.public.blastapi.io")
    print("     STARKNET_NETWORK=sepolia")
    print()
    print("🔍 Verify Configuration:")
    print("   • Check logs when bot starts")
    print("   • Should see: 'Initialized Starknet payment API on mainnet'")
    print()


if __name__ == "__main__":
    main()
