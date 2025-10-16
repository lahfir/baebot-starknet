import re
import logging
from typing import Dict, List, Any
from pydantic import BaseModel

# Setup logging
logger = logging.getLogger(__name__)


class SpamAnalysis(BaseModel):
    is_ad: bool
    confidence: float
    reason: str
    detected_patterns: Dict[str, List[str]]
    special_cases: Dict[str, bool]
    sensitivity: str


class SpamFilter:
    def __init__(self, sensitivity: str = "medium"):
        self.spam_sensitivity = sensitivity
        self._init_patterns()
        self._init_weights()
        self._init_thresholds()

    def _init_patterns(self):
        """Initialize detection patterns"""
        self.patterns = {
            # Marketing/Promotion patterns
            "marketing_terms": {
                "shill",
                "raid",
                "exposure",
                "visibility",
                "asap",
                # "marketing manager",
                # "collaboration",
                # "listing",
                # "invitation",
                # "dm me",
                # "dm if",
                # "contact me",
                # "inbox",
                # "private group",
                # "join now",
            },
            # Crypto-specific terms
            "crypto_terms": {
                "token",
                "mcap",
                "memecoin",
                "solana",
                "supply",
                "holders",
                "upgraded",
                "liquidity",
                "trading",
                "launch",
                "project",
                "meta",
                # "version",
                # "v2",
                # "airdrop",
                # "presale",
                # "whitelist",
            },
            # Scam/Warning terms
            "scam_terms": {
                "dev is selling",
                "fake project",
                "dev selling",
                "replication",
                "imitation",
                "cheaters",
                "dev farm",
                "dev sold",
                "knockoff",
                "rug pull",
                "scammers",
                "babycat",
                "careful",
                "farmers",
                "farming",
                "get out",
                "ruggers",
                "rugging",
                "rugpull",
                "s c a m",
                "scammed",
                "selling",
                "erfeit",
                "farmer",
                "forged",
                "rugged",
                "scammy",
                "seller",
                "supply",
                "$book",
                "cheat",
                "fraud",
                "monad",
                "r u g",
                "s cam",
                "sc am",
                "sca m",
                "cate",
                "copy",
                "fake",
                "farm",
                "r ug",
                "ru g",
                "scam",
                "sell",
                "sold",
                "rug",
                "bundled",
                "bundle",
                "bundler",
                "heavy bundle",
                "heavily bundled",
                "bundle rug",
                "bundle scam",
                "nuked",
                "nuke",
            },
            # Suspicious formatting patterns
            "formatting": {
                r"[A-Z]{2,}\s+[A-Z]{2,}",  # Multiple uppercase words
                r"\d+[kmb]?\s*mcap",  # Market cap mentions
                r"v\d+",  # Version numbers
                r"[!?]{999,}",  # Effectively disable simple punctuation repetition trigger
                r"[A-Z0-9]{4,}",  # Suspicious caps
                r"\$[A-Za-z]+",  # Token symbols
            },
            # Urgency indicators
            "urgency_terms": {
                "asap",
                "hurry",
                "quick",
                "fast",
                "limited",
                "soon",
                "coming soon",
                "don't miss",
                "exclusive",
                "now",
            },
            # Suspicious links/contacts
            "contact_patterns": {
                r"t\.me/\+?[a-zA-Z0-9_-]+",  # Telegram links
                r"dm\s+(?:me|if|for|to)",  # DM requests
                r"contact\s+(?:me|admin|us)",  # Contact requests
                r"https?://[^\s]+",  # General URLs
                r"t\.me/\+cgzahshae51jmgzl#",  # Specific Telegram link from your list
            },
            # Spam indicators
            "spam_indicators": {
                r"\d+[kmb]",  # Large numbers with k/m/b
                # Only flag repeated non-alphanumeric symbols excluding common punctuation like . ! ?
                r"([^\w\s\.\!\?])\1{2,}",
                r"(?i)(?:dm|pm|contact).*(?:admin|me|now)",  # Contact patterns
                r"(?i)(?:new|upgraded|v2).*(?:version|token)",  # Upgrade scams
            },
        }

    def _init_weights(self):
        """Initialize category weights"""
        self.score_weights = {
            "marketing_terms": 0.3,
            "crypto_terms": 0.25,
            "scam_terms": 0.6,  # Higher weight for scam terms
            "formatting": 0.15,
            "urgency_terms": 0.2,
            "contact_patterns": 0.4,
            "spam_indicators": 0.5,
        }

    def _init_thresholds(self):
        """Initialize sensitivity thresholds"""
        self.thresholds = {"low": 1.0, "medium": 0.7, "high": 0.4}

    def set_sensitivity(self, sensitivity: str):
        """Update spam detection sensitivity"""
        if sensitivity in self.thresholds:
            self.spam_sensitivity = sensitivity

    async def analyze_message(self, message_text: str) -> SpamAnalysis:
        """Analyze a message for spam content"""
        try:
            # Get detailed pattern matches
            detected_patterns = self._check_message_patterns(message_text)

            # Calculate weighted score
            spam_score = sum(
                len(patterns) * self.score_weights.get(category, 0.3)
                for category, patterns in detected_patterns.items()
            )

            threshold = self.thresholds.get(
                self.spam_sensitivity, self.thresholds["medium"]
            )

            # Check for special cases
            special_cases = self._check_special_cases(message_text)

            # Determine reason based on detected patterns
            reason = self._generate_spam_reason(detected_patterns, special_cases)

            return SpamAnalysis(
                is_ad=spam_score >= threshold,
                confidence=min(spam_score / 2, 1.0),  # Normalize confidence to 0-1
                reason=reason,
                detected_patterns=detected_patterns,
                special_cases=special_cases,
                sensitivity=self.spam_sensitivity,
            )

        except Exception as e:
            logger.error(f"Error in spam analysis: {e}")
            return SpamAnalysis(
                is_ad=False,
                confidence=0,
                reason="Error in spam analysis",
                detected_patterns={},
                special_cases={},
                sensitivity=self.spam_sensitivity,
            )

    def _check_special_cases(self, message_text: str) -> Dict[str, bool]:
        """Check for special spam indicators"""
        return {
            "multiple_emojis": len(re.findall(r"[\U0001F300-\U0001F9FF]", message_text))
            > 3,
            "excessive_caps": (
                sum(1 for c in message_text if c.isupper()) / len(message_text) > 0.3
                if message_text
                else False
            ),
            "telegram_invite": bool(re.search(r"t\.me/\+", message_text)),
            "suspicious_formatting": bool(re.search(r"[A-Z0-9]{5,}", message_text)),
        }

    def _check_message_patterns(self, message_text: str) -> Dict[str, List[str]]:
        """
        Analyze message for various spam patterns and return detailed results.
        """
        msg_lower = message_text.lower()
        detected: Dict[str, List[str]] = {
            category: [] for category in self.patterns.keys()
        }

        # Check for common spam phrases and patterns
        phrases = {
            "shill_phrases": [
                r"shill\s*team",
                r"shill\s*leader",
                r"raid\s*team",
                r"shield\s*raiders",
                r"hypers",
                r"ama\s*listeners",
            ],
            "promotion_phrases": [
                r"boost.*visibility",
                r"maximum\s*exposure",
                r"top\s*trend",
                r"marketing\s*campaign",
                r"collaboration",
                r"partnership",
            ],
            "scam_phrases": [
                r"upgraded.*token",
                r"version.*2",
                r"v2.*supplies",
                r"new.*version",
                r"return.*supplies",
                r"previous.*supplies",
            ],
            "urgency_phrases": [
                r"coming\s*soon",
                r"don't\s*miss",
                r"limited\s*time",
                r"hurry\s*up",
                r"last\s*chance",
            ],
        }

        # Check each pattern category
        for category, terms in self.patterns.items():
            if category in ["formatting", "contact_patterns", "spam_indicators"]:
                # Regex patterns
                for pattern in terms:
                    if re.search(pattern, message_text, re.IGNORECASE):
                        detected[category].append(pattern)
            else:
                # Word/phrase patterns
                for term in terms:
                    if term in msg_lower:
                        detected[category].append(term)

        # Check for complex phrases
        for category, phrase_patterns in phrases.items():
            for pattern in phrase_patterns:
                if re.search(pattern, msg_lower):
                    detected[category] = detected.get(category, [])
                    detected[category].append(pattern)

        # Check for suspicious number patterns
        number_patterns = [
            r"\d+\s*k(?:k)?",  # e.g., "100k", "50kk"
            r"\d+\s*m(?:ln)?",  # e.g., "1m", "2mln"
            r"\d+\s*(?:usd|usdt|eth|btc)",  # e.g., "1000 USDT"
            r"\$\s*\d+",  # e.g., "$1000"
        ]

        for pattern in number_patterns:
            if matches := re.findall(pattern, message_text, re.IGNORECASE):
                detected["suspicious_numbers"] = detected.get("suspicious_numbers", [])
                detected["suspicious_numbers"].extend(matches)

        # Check for suspicious formatting
        formatting_patterns = {
            # Only flag excessive repetition of letters; allow punctuation like !!! or ... without flagging
            "repeated_chars": r"([A-Za-z])\1{4,}",
            "excessive_spacing": r"\s{4,}",  # excessive spaces
            "mixed_caps": r"[A-Z][a-z][A-Z][a-z]",  # alternating caps
            "zero_substitution": r"\b[A-Za-z]*[0O][A-Za-z]*[0O][A-Za-z]*\b",  # e.g., "S0L0"
        }

        for name, pattern in formatting_patterns.items():
            if matches := re.findall(pattern, message_text):
                detected["suspicious_formatting"] = detected.get(
                    "suspicious_formatting", []
                )
                detected["suspicious_formatting"].extend(matches)

        # Check for contact/link patterns
        contact_patterns = {
            "telegram_links": r"t\.me/[+]?\w+",
            "telegram_mentions": r"@\w+",
            "web_links": r"https?://\S+",
            "contact_requests": r"(?:dm|pm|contact).*(?:me|admin|now)",
        }

        for name, pattern in contact_patterns.items():
            if matches := re.findall(pattern, message_text, re.IGNORECASE):
                detected["contact_patterns"] = detected.get("contact_patterns", [])
                detected["contact_patterns"].extend(matches)

        # Remove empty categories
        return {k: v for k, v in detected.items() if v}

    def _generate_spam_reason(
        self, patterns: Dict[str, List[str]], special_cases: Dict[str, bool]
    ) -> str:
        """Generate a human-readable reason for spam classification"""
        reasons = []

        if patterns.get("shill_phrases"):
            reasons.append("Contains shilling/raid team references")
        if patterns.get("scam_phrases"):
            reasons.append("Contains suspicious token/upgrade claims")
        if patterns.get("promotion_phrases"):
            reasons.append("Contains promotional language")
        if patterns.get("contact_patterns"):
            reasons.append("Contains suspicious contact requests/links")
        if patterns.get("suspicious_numbers"):
            reasons.append("Contains suspicious number patterns")
        if special_cases.get("excessive_caps"):
            reasons.append("Uses excessive capital letters")
        if special_cases.get("telegram_invite"):
            reasons.append("Contains Telegram invite link")

        if not reasons:
            return "General spam patterns detected"

        return "; ".join(reasons)
