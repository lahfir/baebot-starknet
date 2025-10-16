#!/bin/bash

# Script to clean sensitive files from git history
# WARNING: This rewrites git history - use with caution!

echo "🔥 Git History Cleaner - Remove Sensitive Files"
echo "================================================"
echo ""
echo "⚠️  WARNING: This will rewrite git history!"
echo "⚠️  Make sure you have a backup before proceeding!"
echo ""

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if BFG is installed
if ! command -v bfg &> /dev/null; then
    echo -e "${YELLOW}BFG Repo Cleaner not found. Installing...${NC}"
    echo ""
    echo "On macOS with Homebrew:"
    echo "  brew install bfg"
    echo ""
    echo "Or download from: https://rtyley.github.io/bfg-repo-cleaner/"
    echo ""
    read -p "Press Enter after installing BFG..."
fi

echo -e "${YELLOW}Files to remove from history:${NC}"
echo "  - .env"
echo "  - *.session"
echo "  - *firebase*.json"
echo ""

read -p "Continue? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Aborted."
    exit 1
fi

echo ""
echo -e "${GREEN}Step 1: Create backup${NC}"
cd ..
BACKUP_DIR="Agent Red-backup-$(date +%Y%m%d%H%M%S)"
cp -r "Agent Red" "$BACKUP_DIR"
echo "✓ Backup created: $BACKUP_DIR"
cd "Agent Red"
echo ""

echo -e "${GREEN}Step 2: Remove sensitive files from git history${NC}"

# Use git filter-branch to remove files
git filter-branch --force --index-filter \
  "git rm --cached --ignore-unmatch .env *.session *firebase*.json" \
  --prune-empty --tag-name-filter cat -- --all

echo ""
echo -e "${GREEN}Step 3: Clean up refs${NC}"
rm -rf .git/refs/original/
git reflog expire --expire=now --all
git gc --prune=now --aggressive

echo ""
echo -e "${GREEN}✅ Git history cleaned!${NC}"
echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "1. Verify .env is not in history: git log --all --full-history -- .env"
echo "2. Force push to hackathon: git push hackathon master --force"
echo "3. IMPORTANT: Rotate all exposed secrets!"
echo ""
echo -e "${RED}⚠️  ROTATE THESE IMMEDIATELY:${NC}"
echo "  - OpenAI API Key"
echo "  - Firebase credentials"
echo "  - Any other secrets in .env"
echo ""

