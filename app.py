import streamlit as st
import pandas as pd
import datetime
from pulp import LpProblem, LpVariable, LpMinimize, lpSum, LpStatus, value

# --------------------------------------------------
# 1. ページ基本設定
# --------------------------------------------------
st.set_page_config(page_title="介護シフト自動作成アプリ", layout="wide")
st.title("🏥 介護シフト自動作成アプリ（2連休・希望者1回優先版）")

# --------------------------------------------------
# 2. 基本設定（人数・年月）
# --------------------------------------------------
st.header("⚙️ 1. 基本設定・スタッフ人数")

col_m, col_y, col_num = st.columns(3)
with col_m:
    today = datetime.date.today()
    year = st.number_input("年", min_value=2024, max_value=2030, value=today.year)
with col_y:
    month = st.number_input("月", min_value=1, max_value=12, value=today.month)
with col_num:
    num_staff = st.slider("スタッフ人数", min_value=6, max_value=8, value=7, key="main_staff_slider")

# 月の日数を計算
if month in [1, 3, 5, 7, 8, 10, 12]:
    num_days = 31
elif month in [4, 6, 9, 11]:
    num_days = 30
else:
    num_days = 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28

days = list(range(1, num_days + 1))
col_date_labels = [f"{d}日" for d in days]
monday_days = [d for d in days if datetime.date(year, month, d).weekday() == 0]

all_staff_pool = ["スタッフA", "スタッフB", "スタッフC", "スタッフD", "スタッフE", "スタッフF", "スタッフG", "スタッフH"]
staff_list = all_staff_pool[:num_staff]

st.info(f"現在の対象スタッフ ({num_staff}人): **{', '.join(staff_list)}**")

shifts = ["早出", "日勤", "遅出", "夜勤", "明け", "公休"]
work_shifts = ["早出", "日勤", "遅出", "夜勤"]

# --------------------------------------------------
# 3. スタッフの個別設定（働き方 ＆ 連勤上限 ＆ 2連休希望）
# --------------------------------------------------
st.header("2. スタッフの個別設定（働き方・連勤上限・2連休希望）")
st.caption("※ 夜勤専従1人、日勤専従1人、残りは通常スタッフとして設定してください。2連休希望にチェックを入れると、月1回分の2連休を優先作成します。")

work_types = {}
staff_max_work = {}
night_exclusive_targets = {}
want_two_day_off = {}

for s in staff_list:
    st.markdown(f"**👤 {s}**")
    c1, c2, c3 = st.columns([2, 2, 2])
    with c1:
        work_types[s] = st.selectbox(
            f"勤務区分 ({s})",
            ["通常", "夜勤専従", "遅出パート（月7回以内）", "日勤専従（夜勤不可）"],
            key=f"wt_{s}"
        )
    with c2:
        staff_max_work[s] = st.number_input(
            f"最大連勤数 ({s})",
            min_value=1, max_value=10, value=3,
            key=f"mw_{s}"
        )
    with c3:
        st.write("")
        st.write("")
        want_two_day_off[s] = st.checkbox(
            f"2連休希望 ({s})",
            value=False,
            key=f"two_off_{s}"
        )
    
    if work_types[s] == "夜勤専従":
        night_exclusive_targets[s] = st.slider(
            f"🌙 {s} の月間夜勤回数（専従）",
            min_value=7, max_value=9, value=8,
            key=f"net_{s}"
        )
        
    st.markdown("---")

# --------------------------------------------------
# 4. 1日の必要人数 ＆ 共通ルール
# --------------------------------------------------
st.header("3. 1日の必要人数 ＆ 共通ルール")
st.caption("※ 早出の連続・偏りを抑え、最終日の夜勤と日勤は最大1人まで（月曜日は日勤1人優先）。通常と日勤専従の早出・遅出は満遍なく配分します。")
col_req1, col_req2, col_req3, col_req4 = st.columns(4)
with col_req1:
    req_early = st.number_input("早出（人/日）", min_value=0, value=1)
with col_req2:
    req_day = st.number_input("日勤（余り枠・0でも可）", min_value=0, value=0)
with col_req3:
    req_late = st.number_input("遅出（人/日）", min_value=0, value=1)
with col_req4:
    req_night = st.number_input("夜勤（人/日）", min_value=0, value=1)

col_r1, col_r2 = st.columns(2)
with col_r1:
    target_off = st.number_input("月間公休数 (通常・日勤専従)", min_value=0, value=9)
with col_r2:
    max_night_normal = st.number_input("月間夜勤上限 (通常スタッフ)", min_value=0, value=5)

# --------------------------------------------------
# 5. シフト別の組み合わせNGペアの設定（オプション）
# --------------------------------------------------
st.header("4. シフト別・同時勤務NGペアの設定（オプション）")
col_sp1, col_sp2, col_sp3, col_sp4 = st.columns(4)
with col_sp1:
    pair1_staff1 = st.selectbox("スタッフ1 (ペア1)", ["なし"] + staff_list, key="p1_s1")
with col_sp2:
    pair1_shift1 = st.selectbox("シフト1 (ペア1)", work_shifts, key="p1_sh1")
with col_sp3:
    pair1_staff2 = st.selectbox("スタッフ2 (ペア1)", ["なし"] + staff_list, key="p1_s2")
with col_sp4:
    pair1_shift2 = st.selectbox("シフト2 (ペア1)", work_shifts, key="p1_sh2_dup")

col_tp1, col_tp2, col_tp3, col_tp4 = st.columns(4)
with col_tp1:
    pair2_staff1 = st.selectbox("スタッフ1 (ペア2)", ["なし"] + staff_list, key="p2_s1")
with col_tp2:
    pair2_shift1 = st.selectbox("シフト1 (ペア2)", work_shifts, key="p2_sh1")
with col_tp3:
    pair2_staff2 = st.selectbox("スタッフ2 (ペア2)", ["なし"] + staff_list, key="p2_s2")
with col_tp4:
    pair2_shift2 = st.selectbox("シフト2 (ペア2)", work_shifts, key="p2_sh2")

# --------------------------------------------------
# 6. 勤務希望・希望休の入力（入力した場所は変更しない）
# --------------------------------------------------
st.header("5. 勤務希望（希望休・指定シフト）")
st.caption("💡 入力後は別のセルか表の外をタップして確定させてから『シフトを作成する』を押してください。入力箇所は変更しません。")

init_data = {col: [""] * len(staff_list) for col in col_date_labels}
df_requests = st.data_editor(
    pd.DataFrame(init_data, index=staff_list),
    key=f"req_table_{year}_{month}_{num_staff}"
)

# --------------------------------------------------
# 7. シフト自動生成実行
# --------------------------------------------------
st.markdown("---")

if st.button("🚀 シフトを作成する", type="primary"):
    model = LpProblem("Care_Shift_Scheduling", LpMinimize)
    
    all_shifts_with_paid = shifts + ["有休"]
    x = {
        (s, d, sh): LpVariable(f"x_{s}_{d}_{sh}", cat="Binary")
        for s in staff_list for d in days for sh in all_shifts_with_paid
    }

    # 希望入力を解析（入力されたセルは変更しない固定値として扱う）
    symbol_to_name = {
        "①": "早出", "②": "日勤", "③": "遅出",
        "④": "夜勤", "⑤": "明け", "休": "公休", "有": "有休"
    }
    fixed_requests = {}
    for s in staff_list:
        for i, d in enumerate(days):
            col_label = col_date_labels[i]
            raw_val = df_requests.loc[s, col_label]
            val = "" if pd.isna(raw_val) else str(raw_val).strip()
            mapped = symbol_to_name.get(val, val)
            fixed_requests[(s, d)] = mapped if mapped in all_shifts_with_paid else None

    normal_staffs = [s for s in staff_list if work_types[s] == "通常"]
    day_only_staffs = [s for s in staff_list if work_types[s] == "日勤専従（夜勤不可）"]
    el_fair_staffs = normal_staffs + day_only_staffs

    # 通常スタッフの夜勤均等化用変数
    max_night_n = LpVariable("max_night_n", lowBound=0, cat="Integer")
    min_night_n = LpVariable("min_night_n", lowBound=0, cat="Integer")
    if len(normal_staffs) > 1:
        for s in normal_staffs:
            n_sum = lpSum([x[s, d, "夜勤"] for d in days])
            model += n_sum <= max_night_n
            model += n_sum >= min_night_n

    # 通常＋日勤専従の早出・遅出均等化用変数
    max_early_el = LpVariable("max_early_el", lowBound=0, cat="Integer")
    min_early_el = LpVariable("min_early_el", lowBound=0, cat="Integer")
    max_late_el = LpVariable("max_late_el", lowBound=0, cat="Integer")
    min_late_el = LpVariable("min_late_el", lowBound=0, cat="Integer")

    if len(el_fair_staffs) > 1:
        for s in el_fair_staffs:
            e_sum = lpSum([x[s, d, "早出"] for d in days])
            l_sum = lpSum([x[s, d, "遅出"] for d in days])
            if work_types[s] == "日勤専従（夜勤不可）":
                model += e_sum <= max_early_el + 2
                model += e_sum >= min_early_el
                model += l_sum <= max_late_el + 2
                model += l_sum >= min_late_el
            else:
                model += e_sum <= max_early_el
                model += e_sum >= min_early_el
                model += l_sum <= max_late_el
                model += l_sum >= min_late_el

    # 早出の連続（d と d+1 で続けて早出）をできるだけ減らす調整変数
    consec_early = {
        (s, d): LpVariable(f"consec_early_{s}_{d}", lowBound=0, upBound=1, cat="Integer")
        for s in staff_list for d in days[:-1]
    }
    for s in staff_list:
        for d in days[:-1]:
            model += x[s, d, "早出"] + x[s, d + 1, "早出"] - 1 <= consec_early[(s, d)]

    # 2連休（希望した人のみに月1回分を優先作成）の判定変数
    two_day_off = {
        (s, d): LpVariable(f"two_day_off_{s}_{d}", lowBound=0, upBound=1, cat="Integer")
        for s in staff_list if want_two_day_off[s] for d in days[:-1]
    }
    one_two_off_cap = {
        s: LpVariable(f"one_two_off_cap_{s}", lowBound=0, upBound=1, cat="Integer")
        for s in staff_list if want_two_day_off[s]
    }
    for s in staff_list:
        if want_two_day_off[s]:
            for d in days[:-1]:
                off_d = x[s, d, "公休"] + x[s, d, "有休"]
                off_next = x[s, d + 1, "公休"] + x[s, d + 1, "有休"]
                model += two_day_off[(s, d)] <= off_d
                model += two_day_off[(s, d)] <= off_next
            # 2連休が何日分できても、優遇対象は「月1回分（上限1）」に抑える
            model += one_two_off_cap[s] <= lpSum([two_day_off[(s, d)] for d in days[:-1]])

    # 月曜日に日勤をできるだけ1人以上入れるための調整変数
    mon_day_shortage = {
        d: LpVariable(f"mon_day_shortage_{d}", lowBound=0, upBound=1, cat="Integer")
        for d in monday_days
    }
    for d in monday_days:
        model += lpSum([x[s, d, "日勤"] for s in staff_list]) + mon_day_shortage[d] >= 1

    # 余分な早出・余分な遅出・余分な夜勤（必要人数超え）を抑える調整変数
    extra_early = {
        d: LpVariable(f"extra_early_{d}", lowBound=0, cat="Integer")
        for d in days
    }
    extra_late = {
        d: LpVariable(f"extra_late_{d}", lowBound=0, cat="Integer")
        for d in days
    }
    extra_night = {
        d: LpVariable(f"extra_night_{d}", lowBound=0, cat="Integer")
        for d in days
    }
    for d in days:
        model += lpSum([x[s, d, "早出"] for s in staff_list]) - req_early <= extra_early[d]
        model += lpSum([x[s, d, "遅出"] for s in staff_list]) - req_late <= extra_late[d]
        model += lpSum([x[s, d, "夜勤"] for s in staff_list]) - req_night <= extra_night[d]

    fairness_penalty = 0
    if len(normal_staffs) > 1:
        fairness_penalty += (max_night_n - min_night_n) * 40
    if len(el_fair_staffs) > 1:
        fairness_penalty += (max_early_el - min_early_el) * 35 + (max_late_el - min_late_el) * 25

    day_only_bonus = 0
    if len(day_only_staffs) > 0:
        day_only_bonus = -lpSum([
            (x[s, d, "早出"] + x[s, d, "遅出"]) * 3
            for s in day_only_staffs for d in days
        ])

    # 2連休希望にチェックを入れた人のみ、月1回分の2連休を優先
    two_off_bonus = lpSum([
        one_two_off_cap[s] * 30
        for s in staff_list if want_two_day_off[s]
    ])

    model += (
        lpSum([mon_day_shortage[d] * 120 for d in monday_days])
        + lpSum([extra_early[d] * 30 for d in days])
        + lpSum([extra_late[d] * 30 for d in days])
        + lpSum([extra_night[d] * 35 for d in days])
        + lpSum([consec_early[(s, d)] * 25 for s in staff_list for d in days[:-1]])
        - two_off_bonus
        + fairness_penalty
        + day_only_bonus
        - lpSum([x[s, d, "日勤"] * 5 for s in staff_list for d in days])
    )

    for s in staff_list:
        w_type = work_types[s]
        s_max_work = staff_max_work[s]

        # 1日につき必ず1つのシフトが入る
        for d in days:
            model += lpSum([x[s, d, sh] for sh in all_shifts_with_paid]) == 1

        # 希望入力の完全固定（入力された箇所は変更しない）
        for d in days:
            req_sh = fixed_requests[(s, d)]
            if req_sh is not None:
                model += x[s, d, req_sh] == 1
            else:
                model += x[s, d, "有休"] == 0

        # 働き方別の個別ルール
        if w_type == "夜勤専従":
            for d in days:
                if fixed_requests[(s, d)] != "早出":
                    model += x[s, d, "早出"] == 0
                if fixed_requests[(s, d)] != "日勤":
                    model += x[s, d, "日勤"] == 0
                if fixed_requests[(s, d)] != "遅出":
                    model += x[s, d, "遅出"] == 0
            target_n_count = night_exclusive_targets[s]
            model += lpSum([x[s, d, "夜勤"] for d in days]) == target_n_count
            model += lpSum([x[s, d, "公休"] for d in days]) == num_days - (
                lpSum([x[s, d, "夜勤"] for d in days]) + lpSum([x[s, d, "明け"] for d in days])
            )

        elif w_type == "遅出パート（月7回以内）":
            for d in days:
                if fixed_requests[(s, d)] != "早出":
                    model += x[s, d, "早出"] == 0
                if fixed_requests[(s, d)] != "日勤":
                    model += x[s, d, "日勤"] == 0
                if fixed_requests[(s, d)] != "夜勤":
                    model += x[s, d, "夜勤"] == 0
                if fixed_requests[(s, d)] != "明け":
                    model += x[s, d, "明け"] == 0
            model += lpSum([x[s, d, "遅出"] for d in days]) <= 7
            model += lpSum([x[s, d, "公休"] for d in days]) == num_days - lpSum([x[s, d, "遅出"] for d in days])

        elif w_type == "日勤専従（夜勤不可）":
            for d in days:
                if fixed_requests[(s, d)] != "夜勤":
                    model += x[s, d, "夜勤"] == 0
                if fixed_requests[(s, d)] != "明け":
                    model += x[s, d, "明け"] == 0
            model += lpSum([x[s, d, "公休"] for d in days]) == target_off

        else:  # 通常スタッフ
            model += lpSum([x[s, d, "公休"] for d in days]) == target_off
            model += lpSum([x[s, d, "夜勤"] for d in days]) <= max_night_normal

        # 最大連勤数の制限
        for d in range(1, num_days - s_max_work + 1):
            work_sum = lpSum([
                x[s, d + i, sh]
                for i in range(s_max_work + 1)
                for sh in work_shifts
            ])
            model += work_sum <= s_max_work

        # 安全・健康管理ルール（夜勤セット ＆ 明け翌日の強制休み）
        for d in range(1, num_days):
            model += x[s, d, "夜勤"] <= x[s, d + 1, "明け"]
            model += x[s, d + 1, "明け"] <= x[s, d, "夜勤"]
            model += x[s, d, "明け"] <= x[s, d + 1, "公休"] + x[s, d + 1, "有休"]

        # 夜勤の連続禁止 ＆ 間隔制御
        for d in range(1, num_days):
            model += x[s, d, "夜勤"] + x[s, d + 1, "夜勤"] <= 1
        for d in range(1, num_days - 1):
            model += x[s, d, "夜勤"] + x[s, d + 2, "夜勤"] <= 1

        # 遅出→早出の禁止
        for d in days[:-1]:
            model += x[s, d, "遅出"] + x[s, d + 1, "早出"] <= 1

    # NGペアの制約
    if pair1_staff1 != "なし" and pair1_staff2 != "なし" and pair1_staff1 != pair1_staff2:
        for d in days:
            model += x[pair1_staff1, d, pair1_shift1] + x[pair1_staff2, d, pair1_shift2] <= 1

    if pair2_staff1 != "なし" and pair2_staff2 != "なし" and pair2_staff1 != pair2_staff2:
        for d in days:
            model += x[pair2_staff1, d, pair2_shift1] + x[pair2_staff2, d, pair2_shift2] <= 1

    # 1日あたりの必要人数チェック ＆ 日勤は最大1人まで ＆ 最終日の夜勤は最大1人まで
    for d in days:
        if req_early > 0:
            model += lpSum([x[s, d, "早出"] for s in staff_list]) >= req_early
        if req_late > 0:
            model += lpSum([x[s, d, "遅出"] for s in staff_list]) >= req_late
        if req_night > 0:
            model += lpSum([x[s, d, "夜勤"] for s in staff_list]) >= req_night
        if req_day > 0:
            model += lpSum([x[s, d, "日勤"] for s in staff_list]) >= req_day

        # 日勤は多くても1人まで
        fixed_day_count = sum(1 for s in staff_list if fixed_requests[(s, d)] == "日勤")
        if fixed_day_count <= 1:
            model += lpSum([x[s, d, "日勤"] for s in staff_list]) <= 1

        # 月の最終日は夜勤が3人など集中しないよう最大1人までに制限
        if d == num_days:
            fixed_last_night_count = sum(1 for s in staff_list if fixed_requests[(s, d)] == "夜勤")
            if fixed_last_night_count <= 1:
                model += lpSum([x[s, d, "夜勤"] for s in staff_list]) <= 1

    status = model.solve()

    if LpStatus[status] == "Optimal":
        st.success("🎉 シフトが綺麗に作成できました！")
        
        result = {}
        for s in staff_list:
            row = []
            for d in days:
                for sh in all_shifts_with_paid:
                    if value(x[s, d, sh]) > 0.5:
                        row.append(sh)
                        break
            result[s] = row
        
        # 画面表示用の記号変換マップ
        symbol_map = {
            "早出": "①",
            "日勤": "②",
            "遅出": "③",
            "夜勤": "④",
            "明け": "⑤",
            "公休": "休",
            "有休": "有"
        }

        result_symbols = {}
        for s in staff_list:
            result_symbols[s] = [symbol_map.get(sh, sh) for sh in result[s]]

        # --- シフト表データの作成 ---
        df_res = pd.DataFrame(result_symbols, index=col_date_labels).T
        
        df_res["早出回数"] = [list(result[s]).count("早出") for s in staff_list]
        df_res["日勤回数"] = [list(result[s]).count("日勤") for s in staff_list]
        df_res["遅出回数"] = [list(result[s]).count("遅出") for s in staff_list]
        df_res["夜勤回数"] = [list(result[s]).count("夜勤") for s in staff_list]
        df_res["明け回数"] = [list(result[s]).count("明け") for s in staff_list]
        df_res["公休回数"] = [list(result[s]).count("公休") for s in staff_list]
        df_res["有休回数"] = [list(result[s]).count("有休") for s in staff_list]
        df_res["実出勤日数"] = df_res["早出回数"] + df_res["日勤回数"] + df_res["遅出回数"] + df_res["夜勤回数"]

        # --- 下側の「日別合計人数」行の追加 ---
        daily_early = [str(sum(1 for s in staff_list if result[s][d-1] == "早出")) for d in days]
        daily_day = [str(sum(1 for s in staff_list if result[s][d-1] == "日勤")) for d in days]
        daily_late = [str(sum(1 for s in staff_list if result[s][d-1] == "遅出")) for d in days]
        daily_night = [str(sum(1 for s in staff_list if result[s][d-1] == "夜勤")) for d in days]
        daily_ake = [str(sum(1 for s in staff_list if result[s][d-1] == "明け")) for d in days]

        empty_summary_vals = ["-"] * 8
        
        df_res.loc["【早出 合計人数】"] = daily_early + empty_summary_vals
        df_res.loc["【日勤 合計人数】"] = daily_day + empty_summary_vals
        df_res.loc["【遅出 合計人数】"] = daily_late + empty_summary_vals
        df_res.loc["【夜勤 合計人数】"] = daily_night + empty_summary_vals
        df_res.loc["【明け 合計人数】"] = daily_ake + empty_summary_vals

        tab1, tab2 = st.tabs(["📅 シフト表 ＆ 左右・上下集計", "📊 スタッフ別 月間回数詳細サマリー"])
        
        with tab1:
            st.subheader("月間シフト一覧（記号表示 ＆ 集計付き）")
            st.dataframe(df_res, use_container_width=True)

        with tab2:
            st.subheader("📊 スタッフ別 月間回数詳細サマリー")
            summary_data = []
            count_shifts = ["早出", "日勤", "遅出", "夜勤", "明け", "公休", "有休"]
            for s in staff_list:
                s_counts = {sh: list(result[s]).count(sh) for sh in count_shifts}
                s_counts["スタッフ名"] = s
                s_counts["実出勤日数"] = s_counts.get("早出", 0) + s_counts.get("日勤", 0) + s_counts.get("遅出", 0) + s_counts.get("夜勤", 0)
                summary_data.append(s_counts)
            
            df_summary = pd.DataFrame(summary_data)
            cols_order = ["スタッフ名", "実出勤日数", "早出", "日勤", "遅出", "夜勤", "明け", "公休", "有休"]
            df_summary = df_summary[[c for c in cols_order if c in df_summary.columns]]
            
            st.dataframe(df_summary.set_index("スタッフ名"), use_container_width=True)

    else:
        st.error("この条件では作成できませんでした。希望入力した箇所と、連勤上限・夜勤明け翌日の休み・公休数のバランスを確認してください。")
