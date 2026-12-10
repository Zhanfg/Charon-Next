#!/usr/bin/env python3
"""Adapt pinned stock SM8750 THN31 copies to Android 6.18 (never shared sources)."""
from pathlib import Path
import sys


def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("stock TMS source does not match the reviewed adaptation")
    return s.replace(old, new)


def port(tree):
    nfc = tree / "nfc/nfc_common.c"
    ese = tree / "ese/ese_driver.c"
    p = once(nfc.read_text(),
             '#include "../../../../include/linux/pinctrl/qcom-pinctrl.h"',
             "#include <linux/pinctrl/qcom-pinctrl.h>")
    q = ese.read_text()
    old = """static int ese_spi_clk_control(struct ese_info *ese, unsigned long arg)
{
    int ret = SUCCESS;
    struct mtk_spi *mt_spi = spi_master_get_devdata(ese->client->master);"""
    if q.count(old) != 1:
        raise ValueError("stock MediaTek clock helper changed; re-audit before building")
    start = q.index(old)
    end = q.index("/*********** PART2: Operation Function Area ***********/", start)
    q = q[:start] + q[end:]
    q = once(q, "        ret = ese_spi_clk_control(ese, arg);",
             "        /* SM8750 uses the Qualcomm SPI controller, not MTK private clocks. */\n"
             "        ret = -EOPNOTSUPP;")
    q = once(q, "client->chip_select, client->master->bus_num",
             "spi_get_chipselect(client, 0), client->controller->bus_num")
    nfc.write_text(p)
    ese.write_text(q)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: prepare_tms_kcompat.py <copied thn31 directory>")
    port(Path(sys.argv[1]))
