import requests
from lxml import etree
import time
import random
import logging
from typing import List, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)


def fetch_tweets(username: str, limit: int = 10, max_retries: int = 3) -> List[str]:
    """
    Fetch tweets from a specific Twitter account using web scraping.

    Args:
        username (str): The Twitter username to fetch tweets from.
        limit (int): The maximum number of tweets to fetch.
        max_retries (int): Maximum number of retry attempts.

    Returns:
        List[str]: A list of tweet contents.
    """
    tweets = []
    url = f"https://x.com/{username}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    retries = 0

    while retries < max_retries:
        try:
            logging.debug(f"Attempting to fetch URL: {url}")
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            logging.debug(f"Response status code: {response.status_code}")

            # Parse the HTML content
            html = etree.HTML(response.content)

            # Use XPath to find tweet elements
            tweet_xpath = "//div[@data-testid='cellInnerDiv']"
            tweet_elements = html.xpath(tweet_xpath)

            logging.debug(f"Number of tweet elements found: {len(tweet_elements)}")

            for tweet in tweet_elements[:limit]:
                # Use the provided XPath to find the tweet text
                tweet_text_xpath = ".//div[@data-testid='tweetText']//span"
                tweet_text_elements = tweet.xpath(tweet_text_xpath)
                if tweet_text_elements:
                    tweet_text = " ".join(
                        [elem.text for elem in tweet_text_elements if elem.text]
                    )
                    tweets.append(tweet_text.strip())
                    logging.debug(
                        f"Tweet found: {tweet_text[:50]}..."
                    )  # Log first 50 chars of tweet

            if tweets:
                break  # Success, exit the retry loop
            else:
                logging.warning("No tweets found in the parsed HTML.")
                retries += 1
        except Exception as e:
            logging.exception(f"Error fetching tweets (attempt {retries + 1})")
            retries += 1
            if retries < max_retries:
                wait_time = random.uniform(5, 10)
                logging.info(f"Retrying in {wait_time:.2f} seconds...")
                time.sleep(wait_time)
            else:
                logging.error("Max retries reached. Unable to fetch tweets.")

    return tweets


def print_tweets(tweets: List[str]) -> None:
    """
    Print the fetched tweets.

    Args:
        tweets (List[str]): A list of tweet contents to print.
    """
    if not tweets:
        logging.warning("No tweets were fetched.")
        return

    for i, tweet in enumerate(tweets, 1):
        print(f"Tweet {i}:")
        print(tweet)
        print("---")


def main() -> None:
    username = input("Enter the Twitter username (without @): ")
    limit = int(input("Enter the number of tweets to fetch: "))

    logging.info(f"Fetching {limit} tweets for user: @{username}")
    tweets = fetch_tweets(username, limit)

    if tweets:
        logging.info(f"Successfully fetched {len(tweets)} tweets.")
        print_tweets(tweets)
    else:
        logging.error("Failed to fetch tweets. Please try the following:")
        print("1. Check your internet connection.")
        print("2. Verify that the Twitter account exists and is public.")
        print("3. Try reducing the number of tweets to fetch.")
        print("4. Wait for a while and try again later.")


if __name__ == "__main__":
    main()
