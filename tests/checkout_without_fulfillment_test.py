#   Copyright 2026 UCP Authors
#
#   Licensed under the Apache License, Version 2.0 (the "License");
#   you may not use this file except in compliance with the License.
#   You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
#   Unless required by applicable law or agreed to in writing, software
#   distributed under the License is distributed on an "AS IS" BASIS,
#   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#   See the License for the specific language governing permissions and
#   limitations under the License.

"""Unit tests for checkouts on a business without the fulfillment extension."""

import json
import unittest

from framework.discovery import UcpProfile
import httpx
from shopping import base

ORIGIN = "https://store.example"
CHECKOUT = "dev.ucp.shopping.checkout"
FULFILLMENT = "dev.ucp.shopping.fulfillment"


def _profile(*capabilities: str) -> UcpProfile:
  """Return a 2026-04-08 profile that advertises `capabilities`."""
  return UcpProfile(
    {
      "ucp": {
        "version": "2026-04-08",
        "capabilities": {
          name: [{"version": "2026-04-08"}] for name in capabilities
        },
      }
    }
  )


class _DigitalStore:
  """A checkout-only business: it sells a download and ships nothing."""

  def __init__(self) -> None:
    self.requests: list[httpx.Request] = []
    self.checkout = {
      "ucp": {
        "version": "2026-04-08",
        "capabilities": {CHECKOUT: [{"version": "2026-04-08"}]},
        "payment_handlers": {},
      },
      "id": "chk_1",
      "status": "ready_for_complete",
      "currency": "USD",
      "line_items": [
        {
          "id": "li_1",
          "quantity": 1,
          "item": {"id": "ebook", "title": "E-book", "price": 900},
          "totals": [
            {"type": "subtotal", "amount": 900},
            {"type": "total", "amount": 900},
          ],
        }
      ],
      "totals": [
        {"type": "subtotal", "amount": 900},
        {"type": "total", "amount": 900},
      ],
      "links": [],
    }

  def handle(self, request: httpx.Request) -> httpx.Response:
    """Answer every request with the checkout."""
    self.requests.append(request)
    status = 201 if request.method == "POST" else 200
    return httpx.Response(status, json=self.checkout)


def _probe(
  store: _DigitalStore, profile: UcpProfile | None
) -> base.ShoppingIntegrationTestBase:
  """Return a suite test whose requests land in `store`, without a server."""

  class Probe(base.ShoppingIntegrationTestBase):
    """A suite test bound to a mock transport."""

    def runTest(self):  # noqa: N802
      """Do nothing; the helpers are called directly."""

  probe = Probe()
  probe.client = httpx.Client(
    base_url=ORIGIN, transport=httpx.MockTransport(store.handle)
  )
  probe._shopping_service_endpoint = f"{ORIGIN}/ucp"
  probe.conformance_config = {}
  probe.fixture_ctx = base.DynamicFixtureContext({"test_fixtures": {}})
  probe.server_profile = profile
  return probe


class CheckoutWithoutFulfillmentTest(unittest.TestCase):
  """The checkout helpers work for a business that ships nothing."""

  def test_create_sends_no_fulfillment_and_selects_none(self):
    """Create Checkout carries no fulfillment block and nothing follows."""
    store = _DigitalStore()
    probe = _probe(store, _profile(CHECKOUT))

    checkout = probe.create_checkout_session()

    self.assertEqual(checkout["id"], "chk_1")
    self.assertEqual([request.method for request in store.requests], ["POST"])
    self.assertNotIn("fulfillment", json.loads(store.requests[0].content))

  def test_ensure_fulfillment_ready_returns_the_checkout_as_is(self):
    """There is no option to select, so the checkout is read as it is."""
    store = _DigitalStore()
    probe = _probe(store, _profile(CHECKOUT))

    checkout = probe.ensure_fulfillment_ready("chk_1")

    self.assertEqual(checkout["id"], "chk_1")
    self.assertEqual([request.method for request in store.requests], ["GET"])

  def test_fulfillment_is_assumed_when_advertised_or_unknown(self):
    """A business that advertises it, or has no profile, gets it as before."""
    store = _DigitalStore()
    self.assertTrue(
      _probe(store, _profile(CHECKOUT, FULFILLMENT)).advertises_fulfillment()
    )
    self.assertTrue(_probe(store, None).advertises_fulfillment())
    self.assertFalse(_probe(store, _profile(CHECKOUT)).advertises_fulfillment())


if __name__ == "__main__":
  unittest.main()
