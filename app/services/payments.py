"""
Square Payment & Ecommerce Service
====================================
Integration with Square for payments, catalog, and order management.
"""

import logging
from flask import current_app
from square.client import Client as SquareClient

logger = logging.getLogger(__name__)


def get_square_client():
    """Get configured Square API client."""
    return SquareClient(
        access_token=current_app.config["SQUARE_ACCESS_TOKEN"],
        environment=current_app.config["SQUARE_ENVIRONMENT"],
    )


def get_catalog_items():
    """Fetch all items from Square catalog for the ecommerce store."""
    try:
        client = get_square_client()
        result = client.catalog.list_catalog(types="ITEM")
        if result.is_success():
            return result.body.get("objects", [])
        logger.error("SQUARE CATALOG ERROR | %s", result.errors)
        return []
    except Exception as e:
        logger.error("SQUARE CATALOG EXCEPTION | %s", str(e))
        return []


def create_payment(source_id, amount_cents, currency="USD", order_id=None, customer_email=None):
    """
    Create a Square payment.
    
    Args:
        source_id: Payment source (nonce from Square Web Payments SDK)
        amount_cents: Amount in cents
        currency: ISO currency code
        order_id: Internal order ID for reference
        customer_email: For receipt
    """
    import uuid
    try:
        client = get_square_client()
        body = {
            "source_id": source_id,
            "idempotency_key": str(uuid.uuid4()),
            "amount_money": {"amount": int(amount_cents), "currency": currency},
            "location_id": current_app.config["SQUARE_LOCATION_ID"],
        }
        if order_id:
            body["reference_id"] = str(order_id)
        if customer_email:
            body["buyer_email_address"] = customer_email

        result = client.payments.create_payment(body=body)

        if result.is_success():
            payment = result.body["payment"]
            logger.info(
                "SQUARE PAYMENT SUCCESS | id=%s | amount=%s | ref=%s",
                payment["id"], amount_cents, order_id
            )
            return {"success": True, "payment_id": payment["id"], "status": payment["status"]}
        else:
            logger.error("SQUARE PAYMENT FAILED | errors=%s", result.errors)
            return {"success": False, "errors": result.errors}

    except Exception as e:
        logger.error("SQUARE PAYMENT EXCEPTION | %s", str(e))
        return {"success": False, "errors": [str(e)]}


def get_payment_status(payment_id):
    """Check status of an existing payment."""
    try:
        client = get_square_client()
        result = client.payments.get_payment(payment_id=payment_id)
        if result.is_success():
            return result.body["payment"]
        return None
    except Exception as e:
        logger.error("SQUARE GET PAYMENT ERROR | %s", str(e))
        return None


def create_checkout_link(line_items, redirect_url, order_reference=None):
    """
    Create a Square checkout link for hosted checkout.
    
    Args:
        line_items: List of dicts with name, quantity, amount_cents
        redirect_url: URL to redirect after payment
        order_reference: Internal reference string
    """
    import uuid
    try:
        client = get_square_client()
        sq_line_items = []
        for item in line_items:
            sq_line_items.append({
                "name": item["name"],
                "quantity": str(item.get("quantity", 1)),
                "base_price_money": {
                    "amount": int(item["amount_cents"]),
                    "currency": item.get("currency", "USD"),
                },
            })

        body = {
            "idempotency_key": str(uuid.uuid4()),
            "order": {
                "location_id": current_app.config["SQUARE_LOCATION_ID"],
                "line_items": sq_line_items,
                "reference_id": order_reference or "",
            },
            "checkout_options": {"redirect_url": redirect_url},
        }

        result = client.checkout.create_payment_link(body=body)
        if result.is_success():
            link = result.body["payment_link"]
            logger.info("SQUARE CHECKOUT LINK | url=%s | ref=%s", link["url"], order_reference)
            return {"success": True, "url": link["url"], "order_id": link.get("order_id")}
        else:
            logger.error("SQUARE CHECKOUT LINK FAILED | %s", result.errors)
            return {"success": False, "errors": result.errors}

    except Exception as e:
        logger.error("SQUARE CHECKOUT EXCEPTION | %s", str(e))
        return {"success": False, "errors": [str(e)]}
