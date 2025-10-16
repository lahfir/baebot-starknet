# Starknet Payment Integration

## Overview

This Telegram bot now supports payments via Starknet blockchain, offering ultra-low fees and fast confirmations while maintaining Ethereum-level security through zero-knowledge rollup technology.

## Features

- **Multiple Token Support**: Pay with STRK, ETH, or WBTC on Starknet
- **Ultra-Low Fees**: Sub-cent transaction costs
- **Fast Confirmations**: 10-30 second block times
- **Transparent Verification**: All transactions verifiable on Starkscan
- **Dual Payment System**: Supports both traditional crypto payments (OxaPay) and Starknet

## Setup

### 1. Install Dependencies

```bash
pip install starknet-py>=0.23.0 web3>=6.0.0
```

### 2. Environment Configuration

Add the following to your `.env` file:

```env
# Starknet Payment Configuration
STARKNET_RPC_URL=https://starknet-mainnet.public.blastapi.io
STARKNET_PAYMENT_ADDRESS=0x_your_starknet_wallet_address
STARKNET_NETWORK=mainnet

# For testnet use:
# STARKNET_RPC_URL=https://starknet-sepolia.public.blastapi.io
# STARKNET_NETWORK=sepolia
```

### 3. Wallet Setup

1. Install a Starknet wallet (Argent X or Braavos)
2. Create or import a wallet
3. Copy your wallet address
4. Set it as `STARKNET_PAYMENT_ADDRESS` in `.env`

## User Flow

### Making a Payment

1. **Initiate Payment**: User selects "Pay with Starknet" option
2. **Choose Token**: Select STRK, ETH, or WBTC
3. **Receive Payment Details**: Bot provides:

   - Amount in selected token (with USD equivalent)
   - Payment address
   - Starkscan explorer link
   - Expiration time (1 hour)

4. **Send Payment**: User sends exact amount from their wallet
5. **Submit TX Hash**: User clicks "I've Sent Payment" and provides transaction hash
6. **Verification**: Bot verifies transaction on Starknet blockchain
7. **Activation**: Channel services activated upon successful verification

### Verifying Payment

Users can verify their payment via:

- Transaction hash submission through bot interface
- Viewing transaction on Starkscan

## Payment Types

- **One-time**: $99 - Lifetime access
- **Weekly**: $15 - 7 days access
- **Monthly**: $50 - 30 days access
- **Daily**: $7 - 24 hours access

## Technical Details

### Payment Verification Process

1. **Transaction Lookup**: Bot queries Starknet RPC for transaction
2. **Status Check**: Verifies transaction status is "SUCCEEDED"
3. **Event Parsing**: Extracts transfer events from transaction
4. **Amount Validation**: Confirms amount matches expected value (±1% tolerance)
5. **Database Update**: Records payment with transaction hash
6. **Channel Activation**: Updates channel status to active

### Database Schema

Payment records include:

```json
{
  "admin_id": 123456789,
  "channel_id": -1001234567890,
  "payment_method": "starknet",
  "token_type": "STRK",
  "amount_usd": 99.0,
  "amount_crypto": 245.67,
  "payment_address": "0x...",
  "token_contract": "0x...",
  "payment_id": "strk_onetime_123456789_-1001234567890_20250116123456",
  "payment_type": "onetime",
  "status": "active",
  "tx_hash": "0x...",
  "created_at": "2025-01-16T12:34:56Z",
  "verified_at": "2025-01-16T12:40:22Z",
  "network": "mainnet"
}
```

### Price Oracle

- **Source**: CoinGecko API
- **Cache Duration**: 60 seconds
- **Supported Pairs**: STRK/USD, ETH/USD, WBTC/USD
- **Update Mechanism**: On-demand with automatic refresh

### Token Contracts (Mainnet)

- **STRK**: `0x04718f5a0fc34cc1af16a1cdee98ffb20c31f5cd61d6ab07201858f4287c938d`
- **ETH**: `0x049d36570d4e46f48e99674bd3fcc84644ddd6b96f7c741b1562b82f9e004dc7`
- **WBTC**: `0x03fe2b97c1fd336e750087d68b9b867997fd64a2661ff3ca5a7c771641e8e7ac`

## Error Handling

### Common Errors

1. **Transaction Not Found**

   - Cause: Transaction still pending or invalid hash
   - Solution: Wait longer or check transaction hash

2. **Amount Mismatch**

   - Cause: Sent amount doesn't match expected
   - Solution: Send exact amount shown in payment request

3. **Transaction Failed**

   - Cause: Transaction reverted on-chain
   - Solution: Check wallet balance and gas, retry payment

4. **Payment Expired**
   - Cause: Payment not completed within 1 hour
   - Solution: Start new payment request

## Monitoring

All Starknet transactions are logged with:

- Payment ID
- Transaction hash
- Amount and token type
- User and channel IDs
- Verification status

View logs in bot console or Logtail dashboard.

## Benefits Over Traditional Payments

1. **Lower Fees**: Typical transaction costs <$0.01 vs several dollars on Ethereum L1
2. **Faster**: ~30 seconds vs minutes on other networks
3. **Transparent**: All transactions publicly verifiable
4. **Secure**: Ethereum-level security through ZK-rollup technology
5. **Flexible**: Multiple token options

## Hackathon Alignment

This integration targets the **Starknet Re{Solve} Hackathon - Next-Gen Payments Track**, demonstrating:

- Real-world payment use case in Telegram bots
- Integration of multiple Starknet tokens
- Price oracle integration for USD conversion
- On-chain transaction verification
- User-friendly payment flow

## Future Enhancements

- [ ] Automatic payment detection without manual TX hash entry
- [ ] Recurring payment smart contracts
- [ ] Multi-signature payment verification
- [ ] Support for additional tokens
- [ ] Refund mechanism for overpayments
- [ ] Payment analytics dashboard

## Support

For issues or questions:

- Check transaction on [Starkscan](https://starkscan.co)
- Review bot logs for error messages
- Verify wallet has sufficient balance
- Ensure correct network (mainnet vs testnet)

## Resources

- [Starknet Documentation](https://docs.starknet.io)
- [Starknet.py GitHub](https://github.com/software-mansion/starknet.py)
- [Starkscan Explorer](https://starkscan.co)
- [Argent X Wallet](https://www.argent.xyz/argent-x/)
- [Braavos Wallet](https://braavos.app/)
