# SPDX-License-Identifier: GPL-3.0-or-later
NAME = "HueRail"
FREE_NAME = "HueRail Lite"
STORE_URL = "https://superhivemarket.com/products/huerail"
COUPON = "HRLITE50"  # Superhive coupon, valid through OFFER_LAST_DAY. Empty hides the offer
OFFER_ENDS = (2027, 2, 1)  # the offer hides itself from this day on
OFFER_LAST_DAY = "January 31, 2027"
UPSELL = True  # False in the build for stores that do not allow advertising inside an upload
ONLY_LINK = ""  # set in the builds for Getly: its uploads may link to our Getly store and nowhere else
COLUMNS = 32  # atlas columns, the same in both editions so files move between them
FREE_STRIPS = 16
PAD = 4
MAX_STOPS = 8
