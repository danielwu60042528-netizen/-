import sqlite3
import json
import pandas as pd
import streamlit as st
from datetime import date

# --- 1. 資料庫初始化與連線 ---
DB_FILE = "ltc_case_management.db"

def get_conn():
    return sqlite3.connect(DB_FILE, check_same_thread=False)

def init_db():
    conn = get_conn()
    c = conn.cursor()
    
    # 基本資料表 (對應 CSV 欄位)
    c.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            case_id TEXT PRIMARY KEY,
            name TEXT,
            gender TEXT,
            age INTEGER,
            district TEXT,
            cms_level TEXT,
            living_status TEXT,
            services TEXT,
            social_worker TEXT,
            open_date TEXT,
            status TEXT
        )
    """)
    
    # 初評表
    c.execute("""
        CREATE TABLE IF NOT EXISTS initial_assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id TEXT,
            assess_date TEXT,
            primary_caregiver TEXT,
            financial_status TEXT,
            physical_cognitive TEXT,
            mental_status TEXT,
            family_support TEXT,
            summary TEXT,
            FOREIGN KEY(case_id) REFERENCES cases(case_id)
        )
    """)
    
    # 季評表
    c.execute("""
        CREATE TABLE IF NOT EXISTS quarterly_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id TEXT,
            quarter TEXT,
            review_date TEXT,
            service_usage TEXT,
            cms_change TEXT,
            goal_achievement TEXT,
            adjustment_plan TEXT,
            FOREIGN KEY(case_id) REFERENCES cases(case_id)
        )
    """)
    
    # 處遇計畫
    c.execute("""
        CREATE TABLE IF NOT EXISTS treatment_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id TEXT,
            plan_date TEXT,
            problem_statement TEXT,
            short_term_goal TEXT,
            long_term_goal TEXT,
            intervention_strategy TEXT,
            target_date TEXT,
            plan_status TEXT,
            FOREIGN KEY(case_id) REFERENCES cases(case_id)
        )
    """)
    
    # 家系圖資料 (以 JSON 儲存成員與關係)
    c.execute("""
        CREATE TABLE IF NOT EXISTS genograms (
            case_id TEXT PRIMARY KEY,
            members_json TEXT,
            relations_json TEXT,
            notes TEXT,
            FOREIGN KEY(case_id) REFERENCES cases(case_id)
        )
    """)
    conn.commit()
    conn.close()

init_db()

# --- 2. 網頁介面設定 ---
st.set_page_config(page_title="長照社工個案管理系統", layout="wide")
st.title("📋 長照社工個案管理系統")

# 側邊欄：CSV 匯入與個案選擇
with st.sidebar:
    st.header("1. 資料匯入")
    uploaded_file = st.file_uploader("匯入個案清冊 CSV", type=["csv"])
    if uploaded_file is not None:
        df_csv = pd.read_csv(uploaded_file)
        if st.button("寫入/更新資料庫"):
            conn = get_conn()
            df_mapped = df_csv.rename(columns={
                "個案編號": "case_id", "個案姓名": "name", "性別": "gender",
                "年齡": "age", "居住行政區": "district", "CMS長照等級": "cms_level",
                "居住狀況": "living_status", "使用服務項目": "services",
                "主責社工": "social_worker", "開案日期": "open_date", "個案狀態": "status"
            })
            df_mapped.to_sql("cases", conn, if_exists="replace", index=False)
            conn.close()
            st.success(f"成功匯入 {len(df_mapped)} 筆個案資料！")

    st.divider()
    st.header("2. 選擇服務個案")
    conn = get_conn()
    cases_df = pd.read_sql("SELECT case_id, name, district, cms_level, status FROM cases", conn)
    conn.close()

    if cases_df.empty:
        st.warning("目前尚無資料，請先從上方匯入 CSV 檔案。")
        st.stop()

    # 篩選器
    status_filter = st.multiselect("個案狀態篩選", options=cases_df["status"].unique(), default=cases_df["status"].unique())
    filtered_cases = cases_df[cases_df["status"].isin(status_filter)]
    
    case_options = filtered_cases.apply(lambda r: f"{r['case_id']} - {r['name']} ({r['district']} / {r['cms_level']})", axis=1).tolist()
    selected_option = st.selectbox("選擇個案", case_options)
    selected_case_id = selected_option.split(" - ")[0]

# 取得當前個案完整基本資料
conn = get_conn()
curr_case = pd.read_sql("SELECT * FROM cases WHERE case_id = ?", conn, params=(selected_case_id,)).iloc[0]
conn.close()

# 頂部個案摘要卡片
st.info(f"**當前個案**：{curr_case['name']}（{curr_case['case_id']}） | **性別/年齡**：{curr_case['gender']} / {curr_case['age']}歲 | **行政區**：{curr_case['district']} | **CMS等級**：{curr_case['cms_level']} | **居住**：{curr_case['living_status']} | **主責社工**：{curr_case['social_worker']} | **狀態**：{curr_case['status']}")

# --- 3. 五大功能分頁 ---
tab1, tab2, tab3, tab4, tab5 = st.tabs(["🗂️ 基本資料總覽", "📝 初評表", "📊 季評表", "🎯 處遇計畫", "🌳 家系圖建立"])

# 分頁 1：基本資料總覽與修改
with tab1:
    st.subheader("個案基本檔案")
    with st.form("edit_basic_form"):
        col1, col2, col3 = st.columns(3)
        cms_list = [f"第{i}級" for i in range(2, 9)]
        cms_idx = cms_list.index(curr_case['cms_level']) if curr_case['cms_level'] in cms_list else 0
        new_cms = col1.selectbox("CMS長照等級", cms_list, index=cms_idx)
        new_living = col2.text_input("居住狀況", value=curr_case['living_status'])
        status_list = ["服務中", "評估中", "暫停服務", "結案"]
        status_idx = status_list.index(curr_case['status']) if curr_case['status'] in status_list else 0
        new_status = col3.selectbox("個案狀態", status_list, index=status_idx)
        new_services = st.text_area("使用服務項目", value=curr_case['services'])
        
        if st.form_submit_button("更新基本資料"):
            conn = get_conn()
            conn.execute("UPDATE cases SET cms_level=?, living_status=?, status=?, services=? WHERE case_id=?",
                         (new_cms, new_living, new_status, new_services, selected_case_id))
            conn.commit()
            conn.close()
            st.success("基本資料已更新！請重新整理頁面檢視最新狀態。")

# 分頁 2：初評表
with tab2:
    st.subheader("新增 / 檢視初評紀錄")
    with st.form("init_assess_form"):
        c1, c2 = st.columns(2)
        assess_date = c1.date_input("評估日期", value=date.today())
        primary_caregiver = c2.text_input("主要照顧者（姓名/關係/年齡）", placeholder="例如：長子 陳大明 / 52歲")
        financial_status = st.text_input("經濟來源與狀況", placeholder="例如：中低收入戶老人生活津貼、子女奉養")
        physical_cognitive = st.text_area("生理與認知功能評估 (ADL/IADL/失智狀況)")
        mental_status = st.text_area("心理與情緒狀態")
        family_support = st.text_area("家庭支持系統與照顧負荷")
        summary = st.text_area("初評需求摘要與建議")
        
        if st.form_submit_button("儲存初評表"):
            conn = get_conn()
            conn.execute("""
                INSERT INTO initial_assessments (case_id, assess_date, primary_caregiver, financial_status, physical_cognitive, mental_status, family_support, summary)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (selected_case_id, str(assess_date), primary_caregiver, financial_status, physical_cognitive, mental_status, family_support, summary))
            conn.commit()
            conn.close()
            st.success("初評表已儲存！")

    conn = get_conn()
    df_init = pd.read_sql("SELECT assess_date AS 評估日期, primary_caregiver AS 主要照顧者, financial_status AS 經濟狀況, summary AS 初評摘要 FROM initial_assessments WHERE case_id=?", conn, params=(selected_case_id,))
    conn.close()
    if not df_init.empty:
        st.write("#### 歷史初評紀錄")
        st.dataframe(df_init, use_container_width=True)

# 分頁 3：季評表
with tab3:
    st.subheader("新增 / 檢視季評紀錄")
    with st.form("quarterly_form"):
        c1, c2, c3 = st.columns(3)
        quarter = c1.text_input("季評期別", value="2026 Q4")
        review_date = c2.date_input("季評日期", value=date.today())
        cms_change = c3.selectbox("CMS等級變化", ["維持原等級", "等級調升（退化）", "等級調降（進步）", "待複評"])
        service_usage = st.text_area("本季服務使用現況與頻率")
        goal_achievement = st.selectbox("處遇目標達成度", ["完全達成", "部分達成", "未達成（需調整策略）"])
        adjustment_plan = st.text_area("下季服務調整建議")
        
        if st.form_submit_button("儲存季評表"):
            conn = get_conn()
            conn.execute("""
                INSERT INTO quarterly_reviews (case_id, quarter, review_date, service_usage, cms_change, goal_achievement, adjustment_plan)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (selected_case_id, quarter, str(review_date), service_usage, cms_change, goal_achievement, adjustment_plan))
            conn.commit()
            conn.close()
            st.success("季評表已儲存！")

    conn = get_conn()
    df_q = pd.read_sql("SELECT quarter AS 期別, review_date AS 評估日期, cms_change AS 等級變化, goal_achievement AS 目標達成度, adjustment_plan AS 調整建議 FROM quarterly_reviews WHERE case_id=?", conn, params=(selected_case_id,))
    conn.close()
    if not df_q.empty:
        st.write("#### 歷史季評紀錄")
        st.dataframe(df_q, use_container_width=True)

# 分頁 4：處遇計畫
with tab4:
    st.subheader("擬定 / 追蹤處遇計畫")
    with st.form("plan_form"):
        c1, c2, c3 = st.columns(3)
        plan_date = c1.date_input("計畫擬定日期", value=date.today())
        target_date = c2.date_input("預計達成日期")
        plan_status = c3.selectbox("執行狀態", ["執行中", "已完成", "暫緩", "修訂中"])
        problem_statement = st.text_area("核心問題與需求陳述")
        short_term_goal = st.text_input("短期目標（1-3個月）")
        long_term_goal = st.text_input("長期目標（6個月以上）")
        intervention_strategy = st.text_area("具體處遇策略與資源連結（含正式/非正式資源）")
        
        if st.form_submit_button("新增處遇計畫"):
            conn = get_conn()
            conn.execute("""
                INSERT INTO treatment_plans (case_id, plan_date, problem_statement, short_term_goal, long_term_goal, intervention_strategy, target_date, plan_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (selected_case_id, str(plan_date), problem_statement, short_term_goal, long_term_goal, intervention_strategy, str(target_date), plan_status))
            conn.commit()
            conn.close()
            st.success("處遇計畫已新增！")

    conn = get_conn()
    geno_row = conn.execute("SELECT members_json, relations_json, notes FROM genograms WHERE case_id=?", (selected_case_id,)).fetchone()
    conn.close()
    
    default_members = json.loads(geno_row[0]) if geno_row else [
        {"姓名": curr_case['name'], "稱謂": "案主", "性別": curr_case['gender'], "年齡": int(curr_case['age']), "同住": "是", "健康/備註": curr_case['cms_level']},
        {"姓名": "", "稱謂": "配偶", "性別": "女" if curr_case['gender']=="男" else "男", "年齡": 75, "同住": "是", "健康/備註": ""}
    ]
    default_relations = json.loads(geno_row[1]) if geno_row else [
        {"成員A": curr_case['name'], "成員B": "", "關係類型": "主要照顧/緊密"}
    ]
    default_notes = geno_row[2] if geno_row else ""

    col_left, col_right = st.columns([1.2, 1])
    
    with col_left:
        st.write("**1. 家庭成員清單**（可直接點擊表格新增或修改列）")
        edited_members = st.data_editor(pd.DataFrame(default_members), num_rows="dynamic", key="members_editor")
        
        st.write("**2. 成員互動關係**")
        edited_relations = st.data_editor(
            pd.DataFrame(default_relations),
            num_rows="dynamic",
            column_config={
                "關係類型": st.column_config.SelectboxColumn("關係類型", options=["婚姻/伴侶", "親子", "主要照顧/緊密", "疏離", "衝突"])
            },
            key="relations_editor"
        )
        geno_notes = st.text_area("家庭動力與生態圖補充說明", value=default_notes)
        
        if st.button("儲存並產生家系圖"):
            conn = get_conn()
            conn.execute("""
                INSERT OR REPLACE INTO genograms (case_id, members_json, relations_json, notes)
                VALUES (?, ?, ?, ?)
            """, (selected_case_id, edited_members.to_json(orient="records", force_ascii=False), edited_relations.to_json(orient="records", force_ascii=False), geno_notes))
            conn.commit()
            conn.close()
            st.success("家系圖資料已儲存！")

    with col_right:
        st.write("**3. 家系圖視覺化預覽**")
        dot_lines = ['digraph Genogram {', 'rankdir=TB;', 'node [fontname="Microsoft JhengHei"];']
        
        for _, m in edited_members.iterrows():
            if not str(m.get("姓名", "")).strip():
                continue
            m_name = str(m["姓名"]).strip()
            shape = "box" if m.get("性別") == "男" else "circle"
            peripheries = "2" if m.get("稱謂") == "案主" else "1"
            color = "lightblue" if m.get("同住") == "是" else "white"
            label = f"{m_name}\\n({m.get('稱謂', '')}, {m.get('年齡', '')}歲)\\n{m.get('健康/備註', '')}"
            dot_lines.append(f'"{m_name}" [label="{label}", shape={shape}, peripheries={peripheries}, style=filled, fillcolor={color}];')
            
        for _, r in edited_relations.iterrows():
            a = str(r.get("成員A", "")).strip()
            b = str(r.get("成員B", "")).strip()
            rel = str(r.get("關係類型", ""))
            if a and b:
                if rel == "衝突":
                    dot_lines.append(f'"{a}" -> "{b}" [label="衝突", color="red", style="dashed", dir="both"];')
                elif rel == "疏離":
                    dot_lines.append(f'"{a}" -> "{b}" [label="疏離", color="gray", style="dotted", dir="none"];')
                elif rel == "主要照顧/緊密":
                    dot_lines.append(f'"{a}" -> "{b}" [label="主要照顧", color="green", penwidth="2.0"];')
                else:
                    dot_lines.append(f'"{a}" -> "{b}" [label="{rel}", dir="none"];')
                    
        dot_lines.append("}")
        dot_code = "\n".join(dot_lines)
        
        try:
            st.graphviz_chart(dot_code)
            st.caption("圖例：方形＝男性、圓形＝女性、雙層框＝案主、淺藍底＝同住家人")
        except Exception as e:
            st.warning("系統尚未安裝 Graphviz 繪圖引擎，以下顯示家系結構代碼：")
            st.code(dot_code)
