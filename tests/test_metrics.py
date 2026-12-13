"""Tahmin-etiket eşleştirme testleri."""

import pytest

from blink.metrics import match_blinks


def test_perfect_match():
    r = match_blinks([(10, 14), (50, 55)], [(10, 14), (50, 55)], tol=0)
    assert (r.tp, r.fp, r.fn) == (2, 0, 0)
    assert r.f1 == 1.0


def test_tolerance_allows_small_offset():
    # Tahmin etiketten 3 kare sonra başlıyor ve çakışmıyor.
    assert match_blinks([(18, 20)], [(10, 15)], tol=3).tp == 1
    assert match_blinks([(18, 20)], [(10, 15)], tol=2).tp == 0


def test_one_to_one_double_detection_is_fp():
    # Aynı kırpma için iki tahmin: biri TP, diğeri FP.
    r = match_blinks([(10, 12), (13, 15)], [(10, 15)], tol=0)
    assert (r.tp, r.fp, r.fn) == (1, 1, 0)


def test_missed_and_false():
    r = match_blinks([(100, 104)], [(10, 14)], tol=5)
    assert (r.tp, r.fp, r.fn) == (0, 1, 1)
    assert r.precision == 0 and r.recall == 0 and r.f1 == 0


def test_greedy_picks_closest():
    # Tahmin 1 iki etikete de yakın; en yakın olana atanmalı ki
    # tahmin 2 de diğer etiketle eşleşebilsin.
    r = match_blinks([(20, 24), (31, 33)], [(18, 22), (26, 30)], tol=3)
    assert (r.tp, r.fp, r.fn) == (2, 0, 0)
    assert r.pairs == [(0, 0), (1, 1)]


def test_ignored_gt_not_counted():
    # Yarım kırpma (ignore): eşleşen tahmin FP değil, kaçırılması FN değil.
    r = match_blinks([(10, 12)], [(10, 12), (40, 42)], tol=0, ignore_gt=[True, True])
    assert (r.tp, r.fp, r.fn) == (0, 0, 0)


def test_predictions_outside_valid_range_ignored():
    r = match_blinks([(5, 8), (100, 103)], [(100, 103)], tol=0, valid_range=(50, 200))
    assert (r.tp, r.fp, r.fn) == (1, 0, 0)


def test_precision_recall_values():
    r = match_blinks([(0, 1), (10, 11), (20, 21), (90, 91)], [(0, 1), (10, 11), (20, 21), (30, 31), (40, 41)], tol=0)
    assert r.precision == pytest.approx(3 / 4)
    assert r.recall == pytest.approx(3 / 5)
    assert r.f1 == pytest.approx(2 * 0.75 * 0.6 / 1.35)


# --- Makale (Soukupová 2016, tez Bölüm 5.2) protokolü: IoU > 0.2, birebir ------

from blink.metrics import interval_iou, match_blinks_iou  # noqa: E402


def test_interval_iou():
    assert interval_iou((0, 9), (0, 9)) == pytest.approx(1.0)
    assert interval_iou((0, 9), (5, 14)) == pytest.approx(5 / 15)
    assert interval_iou((0, 4), (5, 9)) == 0.0


def test_iou_protocol_threshold():
    # 2 karelik tespit, 10 karelik etiketin içinde: IoU 0.2 -> eşik "üzeri" değil, eşleşmez.
    r = match_blinks_iou([(4, 5)], [(0, 9)])
    assert (r.tp, r.fp, r.fn) == (0, 1, 1)
    r = match_blinks_iou([(4, 6)], [(0, 9)])  # IoU 0.3
    assert (r.tp, r.fp, r.fn) == (1, 0, 0)


def test_iou_protocol_one_to_one_highest_iou_first():
    # İki tespit aynı etikete: yüksek IoU'lu eşleşir, diğeri FP.
    r = match_blinks_iou([(0, 2), (2, 8)], [(1, 8)])
    assert (r.tp, r.fp, r.fn) == (1, 1, 0)
    assert r.pairs == [(1, 0)]


def test_iou_protocol_valid_range():
    r = match_blinks_iou([(0, 3), (20, 25)], [(20, 26)], valid_range=(10, 100))
    assert (r.tp, r.fp, r.fn) == (1, 0, 0)
