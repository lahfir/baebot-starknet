# Bae Bot - Starknet Payment Integration

> **Starknet Re{Solve} Hackathon Submission - Next-Gen Payments Track**

![Python](https://img.shields.io/badge/python-3.10+-blue.svg)
![Starknet](https://img.shields.io/badge/starknet-mainnet-purple.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

## 🌟 Overview

Bae Bot is a production Telegram bot managing **80+ communities with 2M+ users**, now powered by Starknet for ultra-low-fee payments. Users can pay for premium features using **STRK, ETH, or WBTC** with **90% cost savings** compared to traditional payment processors.

### Key Metrics

- 📊 **80+ Telegram Groups**
- 👥 **2M+ Total Users**
- 💰 **$0.01 Transaction Fees** (vs $5+ traditional)
- ⚡ **30-Second Confirmations**
- 🔗 **Multi-Token Support** (STRK/ETH/WBTC)

---

## 💡 Why Starknet?

Traditional crypto payments charged $3-5 per transaction, making micropayments economically impossible. Starknet's ZK-rollup technology enables:

✅ **Sub-cent fees**: Pay $0.01 instead of $5  
✅ **Fast finality**: 30-second confirmations  
✅ **Ethereum security**: Secured by Ethereum L1  
✅ **Scalability**: Handle millions of users  
✅ **Multi-token**: STRK, ETH, WBTC in one flow

---

## 🚀 Features

### Starknet Payment Integration

- **Multi-token payments**: STRK, ETH, or WBTC
- **Real-time pricing**: USD to crypto conversion via CoinGecko
- **On-chain verification**: Transaction validation via Starknet RPC
- **Dual verification**: Button flow + `/verifypayment` command
- **Transparent**: All payments viewable on Starkscan

### Bot Management Features

- Group moderation & spam filtering
- User engagement tracking & leaderboards
- Scheduled inactive user removal
- Custom filters & auto-responses
- Ad space management
- Global message broadcasting

---

## 🏗️ Architecture

```
User → Telegram → Bot → StarknetPaymentAPI → Starknet RPC
                  ↓           ↓
              MongoDB    PriceOracle → CoinGecko API
```

### Tech Stack

- **Backend**: Python 3.10+ with Telethon
- **Blockchain**: starknet-py for Starknet integration
- **Database**: MongoDB for payment tracking
- **Price Oracle**: CoinGecko API with 60s caching
- **Deployment**: Heroku (production)

---

## 📦 Installation

### Prerequisites

- Python 3.10+
- MongoDB
- Starknet wallet (Argent X or Braavos)
- Telegram Bot Token

### Quick Start

1. **Clone the repository**

```bash
git clone <your-repo-url>
cd baebot-starknet
```

2. **Install dependencies**

```bash
pip install -r requirements.txt
```

3. **Configure environment**

```bash
cp .env.example .env
# Edit .env with your credentials
```

4. **Setup Starknet**

```bash
python setup_starknet.py
```

5. **Run the bot**

```bash
python bot.py
```

---

## 🔧 Configuration

### Required Environment Variables

```env
# Telegram
API_ID=your_telegram_api_id
API_HASH=your_telegram_api_hash
BOT_TOKEN=your_bot_token

# MongoDB
MONGO_URI=mongodb://localhost:27017/

# Starknet
STARKNET_RPC_URL=https://starknet-mainnet.public.blastapi.io
STARKNET_PAYMENT_ADDRESS=0x_your_wallet_address
STARKNET_NETWORK=mainnet

# Optional
OPENAI_API_KEY=your_openai_key
OXAPAY_API_KEY=your_oxapay_key  # Legacy payments
```

---

## 💳 Payment Flow

### User Experience

1. **Select Payment Method**

   - Click "⚡ Pay with Starknet"

2. **Choose Token**

   - STRK, ETH, or WBTC

3. **Get Payment Details**

   ```
   💰 Amount: 829.67 STRK ($99)
   📍 Address: 0x...
   ⏰ Expires: 1 hour
   ```

4. **Send Payment**

   - Open Starknet wallet
   - Send exact amount

5. **Verify Payment**

   - Click "✅ I've Sent Payment"
   - Enter transaction hash
   - OR use `/verifypayment <tx_hash>`

6. **Instant Activation** 🎉

### Technical Flow

```python
# 1. Create payment request
payment = await starknet_payment.create_payment_request(
    amount_usd=99,
    token="STRK",
    user_id=user_id,
    channel_id=channel_id
)

# 2. User sends payment from wallet

# 3. Verify transaction on-chain
is_valid = await starknet_payment.verify_transaction(
    tx_hash=user_tx_hash,
    expected_amount=payment["amount_crypto"],
    token="STRK"
)

# 4. Activate channel if verified
if is_valid:
    activate_channel_services()
```

---

## 📊 Code Structure

```
/Users/lahfir/Documents/Projects/BOTS/Agent Red/
├── bot.py                          # Main bot logic (6998 lines)
├── starknet_payment.py             # Starknet integration (348 lines)
├── price_oracle.py                 # USD↔crypto conversion (137 lines)
├── oxapay.py                       # Legacy payment system
├── spam_filter.py                  # AI spam detection
├── cache_manager.py                # Performance optimization
├── firebase_utils.py               # Image storage
├── requirements.txt                # Dependencies
├── setup_starknet.py              # Configuration helper
├── STARKNET_INTEGRATION.md        # Full documentation
├── IMPLEMENTATION_SUMMARY.md      # Technical details
└── QUICK_START.md                 # User guide
```

---

## 🎯 Hackathon Achievements

### Technical Excellence

✅ **Production-ready** code serving 2M users  
✅ **Complete integration** with backward compatibility  
✅ **On-chain verification** via Starknet RPC  
✅ **Multi-token support** in unified flow  
✅ **Real-time price conversion** with caching  
✅ **Dual verification methods** for UX flexibility

### Innovation

✅ **First Telegram bot** with native Starknet payments  
✅ **90% fee reduction** enabling micropayments  
✅ **Transparent transactions** via Starkscan  
✅ **Seamless UX**: USD pricing, crypto payment

### Impact

✅ **Real users**: 2M across 80+ communities  
✅ **Cost savings**: $5 → $0.01 per transaction  
✅ **Scalability**: Proven at scale  
✅ **Accessibility**: Makes blockchain payments practical

---

## 🏆 What We Learned

1. **Starknet's scalability is production-ready**: Sub-cent fees work at scale
2. **ZK-rollup architecture**: Understanding execution vs finality timing
3. **Event parsing**: Working with Starknet transaction structures
4. **Price oracle design**: Balancing freshness vs API rate limits
5. **UX matters**: Users want USD prices but crypto payments—oracles solve this

---

## 🔮 Future Roadmap

### Phase 1 (Post-Hackathon)

- [ ] Automatic payment detection via webhooks
- [ ] Testnet support for experimentation
- [ ] Payment analytics dashboard
- [ ] Refund mechanism

### Phase 2

- [ ] Smart contract escrow for subscriptions
- [ ] Multi-signature verification
- [ ] USDC/DAI stablecoin support
- [ ] Payment batching optimization

### Phase 3

- [ ] NFT-based membership passes
- [ ] Community reward tokens
- [ ] DeFi integration (staking)
- [ ] Cross-chain bridges (Bitcoin via Atomiq)

---

## 📚 Documentation

- **[Quick Start Guide](QUICK_START.md)** - User-friendly setup
- **[Integration Guide](STARKNET_INTEGRATION.md)** - Technical documentation
- **[Implementation Summary](IMPLEMENTATION_SUMMARY.md)** - Architecture details
- **[Setup Script](setup_starknet.py)** - Automated configuration

---

## 🤝 Contributing

This is a hackathon submission, but contributions are welcome!

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

---

## 📄 License

[Add your license here]

---

## 🏅 Hackathon Details

**Event:** Starknet Re{Solve} Hackathon  
**Track:** Next-Gen Payments  
**Submission Date:** October 2025  
**Team:** Bae Bot

---

## 🔗 Links

- **Live Bot**: [@BaeBoT_TechBot](https://t.me/BaeBoT_TechBot)
- **Starkscan**: [View Payments](https://starkscan.co)
- **Starknet Docs**: [docs.starknet.io](https://docs.starknet.io)
- **Hackathon**: [Devpost Link](https://resolve-starknet.devpost.com)

---

## 📞 Contact

[Add your contact information]

---

<div align="center">
  
**Built with ❤️ using Starknet**

_Making blockchain payments practical for real users_

</div>
