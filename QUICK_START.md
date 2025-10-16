# Quick Start Guide - Starknet Payments

## For Bot Administrators

### Setup (5 minutes)

1. **Install Dependencies**

   ```bash
   pip install starknet-py>=0.23.0 web3>=6.0.0
   ```

2. **Create Starknet Wallet**

   - Install [Argent X](https://www.argent.xyz/argent-x/) or [Braavos](https://braavos.app/)
   - Create new wallet
   - Save your address (starts with `0x`)

3. **Configure Environment**

   Add to your `.env` file:

   ```env
   STARKNET_RPC_URL=https://starknet-mainnet.public.blastapi.io
   STARKNET_PAYMENT_ADDRESS=0x_your_wallet_address_here
   STARKNET_NETWORK=mainnet
   ```

4. **Restart Bot**
   ```bash
   python bot.py
   ```

### Test on Testnet (Recommended)

Before going live, test on Sepolia testnet:

```env
STARKNET_RPC_URL=https://starknet-sepolia.public.blastapi.io
STARKNET_NETWORK=sepolia
```

Get testnet tokens from [Starknet Faucet](https://faucet.goerli.starknet.io/).

---

## For Users

### How to Pay with Starknet

#### Step 1: Choose Payment Method

When the bot asks for payment, select:

```
⚡ Pay with Starknet - $99
```

#### Step 2: Select Token

Choose your preferred token:

- 💎 **STRK** (Starknet native token)
- 🔷 **ETH** (Ethereum on Starknet)
- ₿ **WBTC** (Wrapped Bitcoin)

#### Step 3: Send Payment

1. Open your Starknet wallet (Argent X or Braavos)
2. Send the **exact amount** shown to the **address** provided
3. Wait for transaction to confirm (~30 seconds)

#### Step 4: Verify Payment

1. Click **"✅ I've Sent Payment"**
2. Copy your transaction hash from wallet
3. Send it to the bot
4. Wait for verification (~10 seconds)

#### Step 5: Done!

Your channel is now active! 🎉

### Example Payment Flow

```
Bot: 🌟 Choose Your Payment Method

[💳 Pay with Crypto (OxaPay) - $99]
[⚡ Pay with Starknet - $99]

You: *Click Starknet*

Bot: 🌟 Select Your Token
[💎 Pay with STRK]
[🔷 Pay with ETH]
[₿ Pay with WBTC]

You: *Click STRK*

Bot:
💰 Amount: 245.67 STRK
💵 USD Value: $99

📍 Send to address:
0x1234567890abcdef...

[✅ I've Sent Payment]

You: *Send from wallet, then click button*

Bot: 📝 Enter Transaction Hash

You: 0xabcd1234...

Bot: 🔍 Verifying your transaction on Starknet...

Bot: ✅ Payment Verified Successfully!
🎉 Your payment has been confirmed
🔗 View on Starkscan
BAE BOT services are now active!
```

---

## Common Issues & Solutions

### "Payment Verification Failed"

**Possible causes:**

- Transaction still pending (wait 30-60 seconds)
- Wrong transaction hash
- Sent wrong amount
- Sent to wrong address

**Solution:**

1. Check transaction on [Starkscan](https://starkscan.co)
2. Verify transaction status is "Success"
3. Confirm amount matches exactly
4. Try submitting hash again

### "Payment Expired"

**Cause:** Didn't complete payment within 1 hour

**Solution:** Start a new payment request

### "Starknet library not available"

**Cause:** Missing dependencies (admin issue)

**Solution:** Admin needs to run:

```bash
pip install starknet-py>=0.23.0
```

---

## Benefits of Starknet Payments

✅ **Ultra-Low Fees**: Pay cents instead of dollars
✅ **Fast**: 30-second confirmations
✅ **Secure**: Ethereum-level security
✅ **Transparent**: Verify on blockchain
✅ **Flexible**: Choose your token

---

## Supported Networks

### Mainnet (Production)

- **RPC**: `https://starknet-mainnet.public.blastapi.io`
- **Explorer**: https://starkscan.co

### Sepolia (Testnet)

- **RPC**: `https://starknet-sepolia.public.blastapi.io`
- **Explorer**: https://sepolia.starkscan.co
- **Faucet**: https://faucet.goerli.starknet.io

---

## Payment Types & Pricing

| Type     | Price | Duration |
| -------- | ----- | -------- |
| One-time | $99   | Lifetime |
| Monthly  | $50   | 30 days  |
| Weekly   | $15   | 7 days   |
| Daily    | $7    | 24 hours |

---

## Wallet Recommendations

### Argent X

- **Type**: Browser extension
- **Download**: https://www.argent.xyz/argent-x/
- **Best for**: Desktop users

### Braavos

- **Type**: Browser extension + Mobile
- **Download**: https://braavos.app/
- **Best for**: Mobile users

Both wallets support all three tokens (STRK, ETH, WBTC).

---

## Getting Help

1. **Check transaction** on Starkscan first
2. **Review error message** from bot
3. **Verify wallet balance** is sufficient
4. **Ensure correct network** (mainnet vs testnet)
5. **Contact support** if issues persist

---

## Security Tips

⚠️ **Never share:**

- Private keys
- Seed phrases
- Wallet passwords

✅ **Always verify:**

- Payment address matches
- Amount is correct
- Network is correct (mainnet/testnet)

✅ **Start small:**

- Test with daily/weekly payment first
- Verify process works
- Then upgrade to one-time

---

## Resources

- **Starknet Docs**: https://docs.starknet.io
- **Starkscan Explorer**: https://starkscan.co
- **Get STRK**: https://www.coinbase.com or https://www.binance.com
- **Learn More**: See `STARKNET_INTEGRATION.md`

---

## Need More Info?

📖 **Full Documentation**: `STARKNET_INTEGRATION.md`
🔧 **Technical Details**: `IMPLEMENTATION_SUMMARY.md`
💬 **Support**: Contact bot admin

---

**Ready to pay?** Type `/start` in the bot! 🚀
