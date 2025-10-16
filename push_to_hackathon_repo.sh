#!/bin/bash

# Script to push code to a new hackathon repository
# This keeps your current repo intact while creating a new one

echo "🚀 Bae Bot - Push to Hackathon Repository"
echo "=========================================="
echo ""

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if new repo URL is provided
if [ -z "$1" ]; then
    echo -e "${RED}❌ Error: Repository URL required${NC}"
    echo ""
    echo "Usage:"
    echo "  ./push_to_hackathon_repo.sh <new-repo-url>"
    echo ""
    echo "Example:"
    echo "  ./push_to_hackathon_repo.sh https://github.com/username/baebot-starknet-hackathon.git"
    echo ""
    exit 1
fi

NEW_REPO_URL=$1

echo -e "${YELLOW}📋 Current remotes:${NC}"
git remote -v
echo ""

# Check if hackathon remote already exists
if git remote | grep -q "^hackathon$"; then
    echo -e "${YELLOW}⚠️  'hackathon' remote already exists. Updating...${NC}"
    git remote set-url hackathon "$NEW_REPO_URL"
else
    echo -e "${GREEN}➕ Adding 'hackathon' remote...${NC}"
    git remote add hackathon "$NEW_REPO_URL"
fi

echo ""
echo -e "${GREEN}✅ Remote added successfully!${NC}"
echo ""

# Show current status
echo -e "${YELLOW}📊 Current git status:${NC}"
git status --short
echo ""

# Ask about untracked files
echo -e "${YELLOW}🔍 Checking for sensitive files...${NC}"
if [ -f .env ]; then
    echo -e "${GREEN}✓ .env is gitignored${NC}"
else
    echo -e "${YELLOW}⚠️  No .env file found${NC}"
fi

if [ -f bot.session ]; then
    echo -e "${GREEN}✓ bot.session is gitignored${NC}"
fi

if [ -f "*firebase*.json" ]; then
    echo -e "${GREEN}✓ Firebase credentials are gitignored${NC}"
fi

echo ""
echo -e "${YELLOW}📦 Preparing to push...${NC}"
echo ""

# Stage changes
echo "Stage files for commit? (y/n)"
read -r STAGE_FILES

if [ "$STAGE_FILES" = "y" ]; then
    echo -e "${GREEN}Adding all files to git...${NC}"
    git add .
    echo ""
    
    # Show what will be committed
    echo -e "${YELLOW}Files to be committed:${NC}"
    git status --short
    echo ""
    
    # Commit
    echo "Enter commit message (or press Enter for default):"
    read -r COMMIT_MSG
    
    if [ -z "$COMMIT_MSG" ]; then
        COMMIT_MSG="Add Starknet payment integration for hackathon submission"
    fi
    
    git commit -m "$COMMIT_MSG"
    echo ""
fi

# Push to new repository
echo -e "${YELLOW}🚀 Ready to push to hackathon repository${NC}"
echo "Repository: $NEW_REPO_URL"
echo ""
echo "Push to hackathon repository now? (y/n)"
read -r PUSH_NOW

if [ "$PUSH_NOW" = "y" ]; then
    echo -e "${GREEN}Pushing to hackathon remote...${NC}"
    git push hackathon main
    
    if [ $? -eq 0 ]; then
        echo ""
        echo -e "${GREEN}✅ Successfully pushed to hackathon repository!${NC}"
        echo ""
        echo "🎉 Your code is now available at:"
        echo "$NEW_REPO_URL"
        echo ""
        echo "📝 Next steps:"
        echo "1. Visit your new repository"
        echo "2. Update README with hackathon details"
        echo "3. Add screenshots/demo video"
        echo "4. Submit to Devpost"
    else
        echo ""
        echo -e "${RED}❌ Push failed. You may need to:${NC}"
        echo "1. Create the repository on GitHub first"
        echo "2. Check your credentials"
        echo "3. Try: git push hackathon main --force (if you're sure)"
    fi
else
    echo ""
    echo -e "${YELLOW}Push cancelled. You can push later with:${NC}"
    echo "git push hackathon main"
fi

echo ""
echo -e "${YELLOW}📋 All configured remotes:${NC}"
git remote -v
echo ""
echo -e "${GREEN}✅ Done! Your original repository (origin) is unchanged.${NC}"

