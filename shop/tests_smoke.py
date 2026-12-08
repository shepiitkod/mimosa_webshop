"""End-to-end smoke tests: every public page, auth, cart, checkout, webhook, admin."""

import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import NewsletterUser, Order, OrderItem, Product

STRIPE = {"STRIPE_SECRET_KEY": "sk_live_dummy", "STRIPE_WEBHOOK_SECRET": "whsec_dummy"}


def make_product(**kw):
    data = dict(
        title="Smoke Candle",
        description="desc",
        price=Decimal("20.00"),
        image="products/test.jpg",
        category=Product.CATEGORY_SCENTED,
        stock=5,
    )
    data.update(kw)
    return Product.objects.create(**data)


class PublicPagesTests(TestCase):
    def setUp(self):
        self.product = make_product()
        self.bento = make_product(title="Bento One", category=Product.CATEGORY_BENTO)

    def test_pages_render(self):
        urls = [
            "/", "/products/", "/products/category/bento-candles/",
            "/products/category/scented-candles/", "/products/category/decorative-candles/",
            "/products/category/ceremony-candles/", "/products/category/new-arrivals/",
            f"/products/{self.product.id}/", f"/products/{self.product.id}/smoke-candle/",
            "/products/bento/", "/products/rose/", "/products/decorative-candles/",
            "/products/plaster-sachets/", "/seconde-vie/", "/about/", "/contact/",
            "/privacy/", "/login/", "/register/", "/cart/", "/cart/detail/",
            "/success/", "/cancel/", "/payments/success/", "/payments/cancel/",
            "/sitemap.xml", "/robots.txt",
        ]
        for url in urls:
            r = self.client.get(url, follow=True)
            self.assertEqual(r.status_code, 200, f"{url} -> {r.status_code}")

    def test_unknown_product_404(self):
        self.assertEqual(self.client.get("/products/99999/x/").status_code, 404)

    def test_newsletter(self):
        r = self.client.post(
            reverse("shop:subscribe_newsletter"),
            json.dumps({"email": "a@b.co"}), content_type="application/json",
        )
        self.assertEqual(r.status_code, 200)
        r = self.client.post(
            reverse("shop:subscribe_newsletter"),
            json.dumps({"email": "a@b.co"}), content_type="application/json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(NewsletterUser.objects.count(), 1)


class AuthTests(TestCase):
    def test_register_login_profile_logout(self):
        r = self.client.post(
            reverse("shop:register_submit"),
            {"username": "newbie", "password1": "Zx9!kqLm2pw", "password2": "Zx9!kqLm2pw"},
        )
        self.assertRedirects(r, reverse("shop:profile"))
        self.assertEqual(self.client.get("/profile/").status_code, 200)
        self.client.get("/logout/")
        self.assertEqual(self.client.get("/profile/").status_code, 302)
        r = self.client.post(
            reverse("shop:login_submit"), {"username": "newbie", "password": "Zx9!kqLm2pw"}
        )
        self.assertRedirects(r, reverse("shop:profile"))

    def test_bad_login(self):
        r = self.client.post(reverse("shop:login_submit"), {"username": "x", "password": "y"})
        self.assertEqual(r.status_code, 200)

    def test_profile_requires_login(self):
        r = self.client.get("/profile/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.url)


@override_settings(**STRIPE)
class CartCheckoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer", "buyer@example.com", "pw-Xk29!zz")
        self.product = make_product()
        self.client.login(username="buyer", password="pw-Xk29!zz")

    def _add(self, qty=2):
        return self.client.post(
            reverse("shop:cart_add", args=[self.product.id]), {"quantity": qty}
        )

    def test_add_update_remove(self):
        self.assertRedirects(self._add(2), reverse("shop:cart_detail"))
        self.assertContains(self.client.get("/cart/"), "Smoke Candle")
        self.client.post(
            reverse("shop:cart_add", args=[self.product.id]),
            {"quantity": 5, "update": "1", "cart_key": str(self.product.id)},
        )
        self.assertEqual(self.client.session["cart"][str(self.product.id)]["quantity"], 5)
        self.client.post(
            reverse("shop:cart_remove", args=[self.product.id]),
            {"cart_key": str(self.product.id)},
        )
        self.assertEqual(self.client.session["cart"], {})

    def test_checkout_requires_login(self):
        self.client.logout()
        r = self.client.post(reverse("shop:create_checkout_session"), {})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.url)

    def test_checkout_without_shipping_is_rejected(self):
        self._add(1)
        r = self.client.post(reverse("shop:create_checkout_session"), {})
        self.assertRedirects(r, reverse("shop:cart_detail"), fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 0)

    def _checkout(self):
        self._add(2)
        with patch("shop.views.stripe.checkout.Session.create") as create:
            create.return_value = SimpleNamespace(url="https://checkout.stripe.com/c/pay/x")
            r = self.client.post(
                reverse("shop:create_checkout_session"),
                {"shipping_country": "FR", "shipping_carrier": "colissimo"},
            )
        return r, create

    def test_checkout_builds_order_and_stripe_session(self):
        r, create = self._checkout()
        self.assertEqual(r.status_code, 302)
        self.assertIn("checkout.stripe.com", r.url)
        order = Order.objects.get()
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.status, Order.STATUS_PROCESSING)
        kw = create.call_args.kwargs
        self.assertEqual(kw["line_items"][0]["price_data"]["unit_amount"], 2000)
        self.assertEqual(kw["metadata"]["order_id"], str(order.id))
        self.assertEqual(self.client.session["cart"], {})

    def test_cancel_restores_cart(self):
        self._checkout()
        self.assertEqual(self.client.get("/cancel/").status_code, 200)
        self.assertTrue(self.client.session["cart"])

    def test_stripe_failure_keeps_cart_and_cleans_order(self):
        self._add(1)
        with patch("shop.views.stripe.checkout.Session.create", side_effect=RuntimeError("boom")):
            r = self.client.post(
                reverse("shop:create_checkout_session"),
                {"shipping_country": "FR", "shipping_carrier": "colissimo"},
            )
        self.assertRedirects(r, reverse("shop:cart_detail"), fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 0)
        self.assertTrue(self.client.session["cart"])

    def _paid_order(self):
        order = Order.objects.create(
            user=self.user, total_amount=Decimal("40.00"), status=Order.STATUS_PROCESSING
        )
        OrderItem.objects.create(
            order=order, product=self.product, quantity=2, price_at_purchase=Decimal("20.00")
        )
        return order

    def test_success_page_does_not_mark_unpaid_session_paid(self):
        order = self._paid_order()
        with patch("shop.views.stripe.checkout.Session.retrieve") as retrieve:
            retrieve.return_value = {
                "metadata": {"order_id": str(order.id)},
                "payment_status": "unpaid",
                "amount_total": 4000,
            }
            self.client.get(reverse("shop:success"), {"session_id": "cs_x"})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PROCESSING)

    def test_success_page_marks_paid_and_decrements_stock_once(self):
        order = self._paid_order()
        data = {
            "metadata": {"order_id": str(order.id)},
            "payment_status": "paid",
            "amount_total": 4000,
        }
        with patch("shop.views.stripe.checkout.Session.retrieve", return_value=data):
            self.client.get(reverse("shop:success"), {"session_id": "cs_x"})
            self.client.get(reverse("shop:success"), {"session_id": "cs_x"})
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PAID)
        self.assertEqual(self.product.stock, 3)

    def test_webhook_marks_paid_and_is_idempotent(self):
        order = self._paid_order()
        event = {
            "type": "checkout.session.completed",
            "data": {"object": {
                "metadata": {"order_id": str(order.id)},
                "payment_status": "paid",
                "amount_total": 4000,
            }},
        }
        with patch("shop.views.stripe.Webhook.construct_event", return_value=event):
            for _ in range(2):
                r = self.client.post(
                    reverse("shop:stripe_webhook"), "{}",
                    content_type="application/json", HTTP_STRIPE_SIGNATURE="t",
                )
                self.assertEqual(r.status_code, 200)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PAID)
        self.assertEqual(self.product.stock, 3)

    def test_webhook_bad_signature(self):
        r = self.client.post(
            reverse("shop:stripe_webhook"), "{}",
            content_type="application/json", HTTP_STRIPE_SIGNATURE="bad",
        )
        self.assertEqual(r.status_code, 400)

    def test_profile_lists_orders(self):
        self._paid_order()
        r = self.client.get("/profile/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Smoke Candle")

    def test_cannot_pay_someone_elses_order(self):
        other = User.objects.create_user("other", "o@example.com", "pw-Xk29!zz")
        order = Order.objects.create(user=other, total_amount=Decimal("5"))
        r = self.client.post(reverse("shop:create_checkout_session_for_order", args=[order.id]))
        self.assertEqual(r.status_code, 404)


class AdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("boss", "boss@example.com", "pw-Xk29!zz")
        self.customer = User.objects.create_user("cust", "c@example.com", "pw-Xk29!zz")
        self.product = make_product()
        self.order = Order.objects.create(
            user=self.customer, total_amount=Decimal("40"), status=Order.STATUS_PAID
        )
        OrderItem.objects.create(
            order=self.order, product=self.product, quantity=2, price_at_purchase=Decimal("20")
        )

    def test_anonymous_cannot_see_admin(self):
        r = self.client.get("/admin/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/login/", r.url)

    def test_customer_cannot_use_admin_apis(self):
        self.client.login(username="cust", password="pw-Xk29!zz")
        for url in ("/admin/api/ai-enhance/", "/admin/api/copilot-action/"):
            r = self.client.post(url, "{}", content_type="application/json")
            self.assertEqual(r.status_code, 302, url)

    def test_admin_pages(self):
        self.client.login(username="boss", password="pw-Xk29!zz")
        pid, oid = self.product.id, self.order.id
        urls = [
            "/admin/", "/admin/shop/", "/admin/shop/product/", "/admin/shop/product/add/",
            f"/admin/shop/product/{pid}/change/", "/admin/shop/order/",
            f"/admin/shop/order/{oid}/change/", "/admin/shop/contestentry/",
            "/admin/shop/orderitem/", "/admin/shop/cartitem/",
            "/admin/shop/newsletteruser/", "/admin/auth/user/",
            "/admin/shop/order/?status__exact=paid", "/admin/shop/product/?q=smoke",
        ]
        for url in urls:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, f"{url} -> {r.status_code}")

    def test_copilot_actions(self):
        self.client.login(username="boss", password="pw-Xk29!zz")

        def act(action, **params):
            return self.client.post(
                "/admin/api/copilot-action/",
                json.dumps({"action": action, "params": params}),
                content_type="application/json",
            )

        r = act("update_order_status", order_id=self.order.id, status="shipped")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(act("update_product_stock", product_id=self.product.id, stock=9).status_code, 200)
        self.assertEqual(act("adjust_product_stock", product_id=self.product.id, delta=-100).status_code, 400)
        self.assertEqual(act("update_product_price", product_id=self.product.id, price="12.5").status_code, 200)
        self.assertEqual(act("update_order_note", order_id=self.order.id, admin_note="hi").status_code, 200)
        self.assertEqual(act("nope").status_code, 400)

    def test_admin_changes_order_via_form_sends_no_crash(self):
        self.client.login(username="boss", password="pw-Xk29!zz")
        r = self.client.get(f"/admin/shop/order/{self.order.id}/change/")
        self.assertEqual(r.status_code, 200)
