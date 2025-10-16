from datetime import datetime, timedelta, timezone
from pymongo import DESCENDING
import requests
import os
from dotenv import load_dotenv

load_dotenv()


class OxaPayAPI:
    BASE_URL = "https://api.oxapay.com/merchants/request"
    MERCHANT_API_KEY = os.getenv("OXAPAY_API_KEY")
    CALLBACK_URL = "https://badactorsbackend-283be9349990.herokuapp.com/oxapay/ipn"
    MONTHLY_RATE = 50
    WEEKLY_RATE = 15
    DAILY_RATE = 7
    ONE_TIME_RATE = 99  # Changed from 20
    RETURN_URL = "https://t.me/BaeBoT_TechBot"
    PAYMENT_WAITING_STATUS = "waiting"

    @staticmethod
    def create_invoice(
        amount,
        currency="USD",
        callback_url=CALLBACK_URL,
        under_paid_cover=None,
        fee_paid_by_payer=None,
        life_time=60,
        order_id="",
        description="",
        return_url=RETURN_URL,
    ):
        payload = {
            "merchant": OxaPayAPI.MERCHANT_API_KEY,
            "amount": amount,
            "callbackUrl": callback_url,
            "lifeTime": life_time,
            "orderId": order_id,
            "description": description,
            "returnUrl": return_url,
            "currency": currency,
        }

        if under_paid_cover is not None:
            payload["underPaidCover"] = under_paid_cover
        if fee_paid_by_payer is not None:
            payload["feePaidByPayer"] = fee_paid_by_payer

        headers = {"Content-Type": "application/json"}

        response = requests.post(OxaPayAPI.BASE_URL, json=payload, headers=headers)

        return response.json()

    @staticmethod
    def handle_response(response):
        result_code = response.get("result")
        message = response.get("message")
        result_messages = {
            100: "Successful operation",
            101: "Validation problem",
            102: "Invalid merchant API key",
            103: "Invalid Payout API key",
            104: "Invalid IP address",
            105: "Invalid currency",
            106: "Invalid network",
            107: "Invalid callbackUrl",
            108: "Invalid returnUrl",
            109: "Amount is too low",
            110: "Amount is too high",
            111: "lifeTime is too short (lifeTime must be > 15)",
            112: "Lifetime is too long (lifeTime must be < 2880)",
            113: "underPaidCover must be >= 0",
            114: "underPaidCover must be <= 60",
            115: "Invalid feePaidByPayer value",
            116: "Invalid trackId",
            117: "Invalid address",
            118: "toAmount cannot be smaller than fromAmount",
            119: "toDate cannot be earlier than fromDate",
            120: "Invalid payCurrency or incorrect symbol",
            121: "Invalid fromCurrency",
            122: "Invalid toCurrency",
            123: "fromCurrency cannot be the same as toCurrency",
            124: "Limit exceeded",
            125: "Receiver address is yours",
            126: "Amount not provided",
            127: "Amount is below the minimum limit",
            128: "Transfer limit exceeded (per transaction)",
            129: "Total daily transfer limit exceeded",
            130: "Insufficient balance",
            131: "An error occurred",
            135: "The transfer of this currency on defined network is disabled",
            500: "Internal error",
        }

        if result_code == 100:
            track_id = response.get("trackId")
            pay_link = response.get("payLink")
            return {
                "success": True,
                "track_id": track_id,
                "pay_link": pay_link,
                "message": message or result_messages[result_code],
            }
        else:
            return {
                "success": False,
                "error": result_messages.get(result_code, "Unknown error occurred"),
                "message": message,
            }

    @staticmethod
    def upgrade_subscription(
        payment_details_collection, admin_id, channel_id, from_plan, to_plan
    ):
        subscription = payment_details_collection.find_one(
            {"admin_id": admin_id, "channel_id": channel_id, "status": "active"}
        )
        if subscription and from_plan == "weekly" and to_plan == "monthly":
            days_remaining = (subscription["next_billing_date"] - datetime.now()).days
            remaining_credit = OxaPayAPI.WEEKLY_RATE / 7 * days_remaining
            amount_due = max(0, OxaPayAPI.MONTHLY_RATE - remaining_credit)
            response = OxaPayAPI.create_invoice(
                amount=amount_due,
                order_id=OxaPayAPI.generate_order_id("upgrade", admin_id, channel_id),
                description="Upgrade to monthly plan",
            )
            result = OxaPayAPI.handle_response(response)
            if result["success"]:
                new_billing_date = datetime.now() + timedelta(days=30)
                payment_details_collection.update_one(
                    {"_id": subscription["_id"]},
                    {
                        "$set": {
                            "plan_type": "monthly",
                            "next_billing_date": new_billing_date,
                            "amount": OxaPayAPI.MONTHLY_RATE,
                            "status": "active",
                        }
                    },
                )
            else:
                print("Failed to upgrade subscription")
        else:
            print("Invalid upgrade path or subscription not found")

    @staticmethod
    def downgrade_subscription(
        payment_details_collection, admin_id, channel_id, from_plan, to_plan
    ):
        payment_details = payment_details_collection.find_one(
            {"admin_id": admin_id, "channel_id": channel_id, "status": "active"}
        )
        if payment_details:
            if from_plan == "monthly" and to_plan == "weekly":
                message = f"Your plan will be converted to weekly at {payment_details['next_billing_date'].strftime('%Y-%m-%d')}"
            elif from_plan == "weekly" and to_plan is None:
                payment_details_collection.update_one(
                    {"_id": payment_details_collection["_id"]},
                    {
                        "$set": {
                            "next_billing_date": None,
                        }
                    },
                )
            else:
                message = "Invalid downgrade path"
        else:
            message = "Subscription not found"

        return message

    @staticmethod
    def check_current_plan_status(user_id, channel_id, payment_details_collection):
        subscription = payment_details_collection.find_one(
            {
                "admin_id": user_id,
                "channel_id": channel_id,
                "status": "active",
            }
        )

        if subscription:
            return {
                "active": True,
                "payment_date": subscription.get("payment_date", ""),
                "amount_paid": subscription.get("amount", ""),
            }
        else:
            return {"active": False}

    @staticmethod
    def generate_order_id(action, admin_id, channel_id):
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"{action}_{admin_id}_{channel_id}_{timestamp}"
