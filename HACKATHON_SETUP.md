# Bae Bot - Starknet Integration Setup

## Repository Information

This is the hackathon submission version of Bae Bot with Starknet payment integration.

### Important Notes

⚠️ **Before Running:**

1. Copy `.env.example` to `.env`
2. Configure all required environment variables
3. Install dependencies: `pip install -r requirements.txt`
4. Set up MongoDB connection
5. Configure Starknet wallet address

### Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Configure Starknet
python setup_starknet.py

# Run the bot
python bot.py
```

### Environment Variables Required

See `.env.example` for all required variables:

- Telegram API credentials
- MongoDB URI
- Starknet RPC URL and wallet address
- Firebase credentials (optional)
- OpenAI API key (optional)
- OxaPay API key (legacy payments)

### Features

- **Starknet Payments**: Pay with STRK, ETH, or WBTC
- **Group Management**: Handle 80+ groups with 2M+ users
- **Spam Filter**: AI-powered spam detection
- **Leaderboards**: Track user engagement
- **Custom Filters**: Automated responses
- **Scheduled Tasks**: Auto-remove inactive users

### Documentation

- `STARKNET_INTEGRATION.md` - Complete Starknet integration guide
- `IMPLEMENTATION_SUMMARY.md` - Technical implementation details
- `QUICK_START.md` - User-friendly setup guide

### Hackathon Submission

**Track:** Next-Gen Payments  
**Project:** Starknet-Powered Telegram Bot Payments  
**Team:** Bae Bot  
**Date:** October 2025

### License

[Add your license here]
