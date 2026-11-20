# CORD-v2 key union (1000 receipts, train+val+test)

## Top-level `ground_truth` keys

| key | receipts |
|---|---|
| dontcare | 1000 |
| gt_parse | 1000 |
| meta | 1000 |
| repeating_symbol | 1000 |
| roi | 1000 |
| valid_line | 1000 |

## `gt_parse` key paths (count = occurrences)

| path | count | python types seen |
|---|---|---|
| `menu` | 1000 | dict:431, list:569 |
| `menu.cnt` | 385 | list:1, str:384 |
| `menu.discountprice` | 9 | str:9 |
| `menu.itemsubtotal` | 1 | str:1 |
| `menu.nm` | 427 | list:3, str:424 |
| `menu.num` | 20 | list:1, str:19 |
| `menu.price` | 429 | str:429 |
| `menu.sub` | 94 | dict:43, list:51 |
| `menu.sub.cnt` | 25 | str:25 |
| `menu.sub.nm` | 42 | str:42 |
| `menu.sub.price` | 29 | str:29 |
| `menu.sub.unitprice` | 1 | str:1 |
| `menu.sub[].cnt` | 79 | str:79 |
| `menu.sub[].nm` | 157 | str:157 |
| `menu.sub[].price` | 62 | str:62 |
| `menu.sub[].unitprice` | 3 | str:3 |
| `menu.unitprice` | 153 | str:153 |
| `menu.vatyn` | 3 | str:3 |
| `menu[].cnt` | 1946 | str:1946 |
| `menu[].discountprice` | 88 | list:4, str:84 |
| `menu[].etc` | 9 | str:9 |
| `menu[].itemsubtotal` | 6 | str:6 |
| `menu[].nm` | 2142 | list:1, str:2141 |
| `menu[].num` | 88 | str:88 |
| `menu[].price` | 2130 | str:2130 |
| `menu[].sub` | 130 | dict:89, list:41 |
| `menu[].sub.cnt` | 20 | str:20 |
| `menu[].sub.nm` | 89 | str:89 |
| `menu[].sub.price` | 23 | str:23 |
| `menu[].sub.unitprice` | 1 | str:1 |
| `menu[].sub[].cnt` | 67 | str:67 |
| `menu[].sub[].nm` | 116 | str:116 |
| `menu[].sub[].price` | 43 | str:43 |
| `menu[].sub[].unitprice` | 9 | str:9 |
| `menu[].unitprice` | 584 | str:584 |
| `sub_total` | 681 | dict:680, list:1 |
| `sub_total.discount_price` | 73 | list:1, str:72 |
| `sub_total.etc` | 76 | list:31, str:45 |
| `sub_total.othersvc_price` | 1 | list:1 |
| `sub_total.service_price` | 123 | str:123 |
| `sub_total.subtotal_price` | 661 | list:8, str:653 |
| `sub_total.tax_price` | 444 | list:6, str:438 |
| `sub_total[].discount_price` | 1 | str:1 |
| `sub_total[].subtotal_price` | 2 | str:2 |
| `sub_total[].tax_price` | 1 | str:1 |
| `total` | 998 | dict:998 |
| `total.cashprice` | 648 | list:8, str:640 |
| `total.changeprice` | 620 | list:1, str:619 |
| `total.creditcardprice` | 151 | list:1, str:150 |
| `total.emoneyprice` | 51 | str:51 |
| `total.menuqty_cnt` | 283 | str:283 |
| `total.menutype_cnt` | 52 | str:52 |
| `total.total_etc` | 33 | str:33 |
| `total.total_price` | 972 | list:1, str:971 |
| `void_menu` | 1 | dict:1 |
| `void_menu.nm` | 1 | str:1 |
| `void_menu.price` | 1 | str:1 |
