import asyncio
import logging
from spam_filter import SpamFilter

# Setup basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_spam_filter():
    """Test the SpamFilter implementation with various test messages."""
    spam_filter = SpamFilter(sensitivity="medium")

    test_messages = [
        # Known spam messages
        """Hey mate  
        I'm a shill leader and I got a based shill team who can raid and Shill your 
        project to give it the maximum exposure and visibility, it deserves in the 
        space; And also, have a based Shield raiders, hypers, Mod, AMA listeners and 
        host who can take care of your project.
        We're ready to boost Trump Ai visibility on Twitter and other platforms. 
        Interested in exploring collaboration?""",
        """DM ME ASAP IF YOU WANT TO BE PART OF MY PRIVATE. 🚀🚀
        https://t.me/+8gsphouPMzkyMzgx""",
        """Please take note of the following information: 
        We have upgraded our tokens to a more advanced model. This upgrade not only 
        strengthens our core MC, but also increases our chances of achieving 
        significant growth. Our goal is to gradually reduce our reliance on luck.
        All previous supplies should be returned to our location at the self-district 
        address. New upgraded VERSION:2 supplies will be distributed to all holders, 
        kindly pls contact me via inbox to be eligible for new v2 tokens!""",
        """Hi admin!
        Whom can I contact with a listing invitation?""",
        """📘🔥❄️❄️ C0MING S0ON - SOLANA
        🐧 B00KofPENGU 
        Book meta + $Pengu. Previously, project hit 38m mcap. We are going to top trend!
        https://t.me/+EBuwtW-YFcM4YWU1""",
        """I need who can help create a memecoin project and also a marketing manager 
        please kindly dm if your are interested..""",
        # Test message with bundle scam terms
        """WARNING: This is a bundle scam! Heavily bundled token. 
        The dev is selling and it's a fake project.""",
        # Legitimate messages that might look like spam
        """🎉 Join us for our FREE community workshop on blockchain technology! 
        Limited seats available.
        RSVP now to secure your spot: https://legitimate-workshop.com""",
        """Quick announcement: We've updated our token listing requirements. 
        Please visit our website for the latest version of our guidelines.""",
        """Urgent: System maintenance notification
        Our platform will undergo scheduled maintenance in 2 hours. Trading will be 
        temporarily suspended. Contact support if you need assistance.""",
        """Don't miss our upcoming AMA session with project developers! 
        Topic: Latest Protocol Updates
        Time: Tomorrow 3PM UTC
        Join here: https://t.me/legitimate_channel""",
        """NEW FEATURE RELEASE! 🎊
        We're excited to launch our upgraded trading interface v2.0! Check out the 
        improved UI and faster execution times. Visit https://real-exchange.com 
        to try it now!""",
        """Community Manager Position Open!
        Looking for an experienced marketing manager to join our team. DM for details 
        or email jobs@legitimate-project.com""",
        """IMPORTANT SECURITY UPDATE
        Please update your wallet to version 2.1 to ensure maximum protection. 
        Download from our official website only.""",
        """🌟 Weekly Project Update 🌟
        - Token burn completed
        - New listings confirmed
        - Marketing campaign launched
        Join our community: https://t.me/real_project""",
        "shill shill shill shill",
    ]

    print("\nSpam Filter Test Results")
    print("=" * 60)

    for i, message in enumerate(test_messages, 1):
        result = await spam_filter.analyze_message(message)

        print(f"\nTest Message {i}:")
        print("-" * 50)
        print(f"Message: {message[:100]}...")
        print(f"Is Spam: {result.is_ad}")
        print(f"Confidence: {result.confidence:.2f}")
        print(f"Sensitivity: {result.sensitivity}")
        print(f"Reason: {result.reason}")

        print("Detected Patterns:")
        for category, patterns in result.detected_patterns.items():
            print(f"  {category}: {patterns}")

        print("Special Cases:", result.special_cases)
        print("-" * 50)


# Sensitivity comparison test
async def test_sensitivity_levels():
    """Test different sensitivity levels with the same message."""
    test_message = """📘🔥 C0MING S0ON - SOLANA
    🐧 B00K Project - Book meta + Pengu. 
    Previously, project hit 30m mcap. Bundle with us to top trend!
    https://t.me/+EBuwtW-YFcM4YWU1"""

    print("\nSensitivity Level Comparison")
    print("=" * 60)

    for sensitivity in ["low", "medium", "high"]:
        spam_filter = SpamFilter(sensitivity=sensitivity)
        result = await spam_filter.analyze_message(test_message)

        print(f"\nSensitivity: {sensitivity}")
        print("-" * 50)
        print(f"Is Spam: {result.is_ad}")
        print(f"Confidence: {result.confidence:.2f}")
        print(f"Reason: {result.reason}")
        print("-" * 50)


# Run the tests
if __name__ == "__main__":
    asyncio.run(test_spam_filter())
    asyncio.run(test_sensitivity_levels())
