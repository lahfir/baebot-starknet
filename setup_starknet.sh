#!/bin/bash

# Starknet Payment Setup Script

echo "🌟 Starknet Payment Configuration"
echo "=================================="
echo ""

# Check if .env exists
if [ ! -f .env ]; then
    echo "❌ .env file not found!"
    echo "Please create a .env file first."
    exit 1
fi

# Check if variables already exist
if grep -q "STARKNET_PAYMENT_ADDRESS" .env; then
    echo "✅ STARKNET_PAYMENT_ADDRESS already configured"
else
    echo ""
    echo "📝 Adding Starknet configuration to .env..."
    echo "" >> .env
    echo "# Starknet Payment Configuration" >> .env
    echo "STARKNET_RPC_URL=https://starknet-mainnet.public.blastapi.io" >> .env
    echo "STARKNET_PAYMENT_ADDRESS=0x0000000000000000000000000000000000000000000000000000000000000000" >> .env
    echo "STARKNET_NETWORK=mainnet" >> .env
    echo "" >> .env
    echo "✅ Starknet configuration added!"
fi

echo ""
echo "⚠️  IMPORTANT: Replace the placeholder address with your real Starknet wallet address"
echo ""
echo "To get a Starknet wallet:"
echo "1. Install Argent X: https://www.argent.xyz/argent-x/"
echo "2. Create a new wallet"
echo "3. Copy your address (starts with 0x)"
echo "4. Edit .env and replace STARKNET_PAYMENT_ADDRESS value"
echo ""
echo "For testing on Sepolia testnet:"
echo "  STARKNET_RPC_URL=https://starknet-sepolia.public.blastapi.io"
echo "  STARKNET_NETWORK=sepolia"
echo ""
echo "After updating .env, restart your bot!"

