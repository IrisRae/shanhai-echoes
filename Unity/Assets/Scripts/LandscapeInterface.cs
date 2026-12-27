using UnityEngine;

public sealed partial class LandscapeTour
{
    private static readonly Color InterfacePaper = new Color32(244, 243, 235, 255);
    private static readonly Color InterfaceMuted = new Color32(196, 210, 208, 255);
    private static readonly Color InterfaceAccent = new Color32(79, 168, 155, 255);
    private static readonly Color InterfaceInk = new Color32(7, 19, 24, 224);
    private static readonly Color FadeColor = new Color32(7, 19, 24, 255);
    private static readonly Color InterfaceBorder = new Color(0.63f, 0.79f, 0.83f, 0.28f);

    private GUIStyle interfaceTitle;
    private GUIStyle interfaceBody;
    private GUIStyle interfaceCaption;
    private GUIStyle interfaceButton;
    private GUIStyle interfaceSection;
    private bool showControlHelp;
    private Vector2 routeScroll;
    private Vector2 cardScroll;
    private Vector2 helpScroll;
    private string lastCardCopy, wrappedCardCopy;
    private float lastCardWidth;
    private GUIStyle cardText;

    private void OnGUI()
    {
        if (hideInterface || HeadsetActive || route == null || route.points == null || route.points.Length == 0)
            return;

        EnsureInterfaceStyles();
        Matrix4x4 previousMatrix = GUI.matrix;
        Color previousColor = GUI.color;
        Color previousContent = GUI.contentColor;
        int previousDepth = GUI.depth;
        float scale = Mathf.Clamp(Mathf.Min(Screen.width / 1280f, Screen.height / 720f), 0.75f, 2f);
        float width = Screen.width / scale;
        float height = Screen.height / scale;
        GUI.matrix = Matrix4x4.TRS(Vector3.zero, Quaternion.identity, Vector3.one * scale);
        GUI.color = Color.white;
        GUI.contentColor = Color.white;
        GUI.depth = 10;

        if (introUntil > 0)
            DrawStartPanel(width, height);
        else
        {
        DrawStatus(new Rect(18, 18, 288, 79));
        if (menuOpened && !DemoActive)
            DrawInterfaceMenu(new Rect(width - 358, 18, 340, Mathf.Min(620, height - 36)));
        else
        {
            if (automatic)
            {
                var list = new Rect(width - 292, 18, 274, route.points.Length * 33 + 26);
                DrawInterfacePanel(list);
                for (int i = 0; i < route.points.Length; i++)
                {
                    var row = new Rect(list.x + 12, list.y + 13 + i * 33, list.width - 24, 30);
                    if (i == viewpoint)
                        DrawInterfaceTint(row, new Color32(31, 77, 73, 225));
                    GUI.Label(new Rect(row.x + 10, row.y + 4, row.width - 16, row.height),
                        route.points[i].name, i == viewpoint ? interfaceBody : interfaceCaption);
                }
            }
            if (showCard && !neuralView) DrawReadingCard(width, height);
            DrawControlHint(width, height);
        }

        if (neuralView && !menuOpened)
        {
            var details = new Rect(18, 108, 330, 98);
            DrawInterfacePanel(details);
            GUI.Label(new Rect(34, 118, 298, 28), "果蝇连接组", interfaceSection);
            GUI.Label(new Rect(34, 151, 298, 48), "6,000 个节点 · 3,072 条连接\n暖色表示正权，蓝色表示负权", interfaceCaption);
        }

        if (IsLocked && !DemoActive && !menuOpened && !automatic && !overlook && !trackingNautilus && !neuralView)
            DrawInterfaceTint(new Rect(width * 0.5f - 1.5f, height * 0.5f - 1.5f, 3, 3), InterfacePaper);

        if (Time.unscaledTime < captureNotice)
        {
            var notice = new Rect(width * 0.5f - 100, 18, 200, 42);
            DrawInterfacePanel(notice);
            GUI.Label(new Rect(notice.x + 14, notice.y + 8, notice.width - 28, 28), captureStatus, interfaceBody);
        }
        float fade = Mathf.Max((fadeInUntil - Time.unscaledTime) * 2,
            automatic && tourExitFade ? (tourTime - TourSeconds + .5f) * 2 : 0);
        if (exitStarted >= 0) fade = (Time.unscaledTime - exitStarted) * 2;
        if (fade > 0)
        {
            Color tint = FadeColor;
            tint.a = Mathf.Clamp01(fade);
            DrawInterfaceTint(new Rect(0, 0, width, height), tint);
        }
        }

        GUI.matrix = previousMatrix;
        GUI.color = previousColor;
        GUI.contentColor = previousContent;
        GUI.depth = previousDepth;
    }

    private void DrawStartPanel(float width, float height)
    {
        DrawInterfaceTint(new Rect(0, 0, width, height), FadeColor);
        var area = new Rect((width - 470) * .5f, (height - 355) * .5f, 470, 355);
        DrawInterfacePanel(area);
        GUI.BeginGroup(area);
        GUI.Label(new Rect(32, 23, 406, 43), "山海回响", interfaceTitle);
        DrawControlRow(78, "WASD", "移动", 410);
        DrawControlRow(110, "鼠标", "转动视角", 410);
        DrawControlRow(142, "T / O", "自动导览 / 全景俯瞰", 410);
        DrawControlRow(174, "V", "切换天气", 410);
        DrawControlRow(206, "左键", "对准信标读取科普卡", 410);
        DrawControlRow(238, "Esc × 2", "退出", 410);
        GUI.Label(new Rect(32, 294, 406, 30), "按任意键开始", interfaceSection);
        GUI.EndGroup();
    }

    private void DrawStatus(Rect area)
    {
        DrawInterfacePanel(area);
        GUI.Label(new Rect(area.x + 16, area.y + 8, area.width - 32, 34), "山海回响", interfaceTitle);
        string mode = "自由漫游";
        if (DemoActive) mode = "场景演示";
        else if (neuralView) mode = "神经剖视";
        else if (trackingNautilus) mode = "鹦鹉螺跟拍";
        else if (automatic) mode = $"导览 {tourTime:0} / {TourSeconds:0} 秒";
        else if (overlook) mode = "全景俯瞰";
        string weatherName = weather == Weather.Sunny ? "晴天" : weather == Weather.Overcast ? "阴天" : "雨天";
        GUI.Label(new Rect(area.x + 16, area.y + 46, area.width - 32, 24), mode + "  ·  " + weatherName, interfaceCaption);
        if (automatic)
            DrawInterfaceTint(new Rect(area.x + 1, area.yMax - 3, (area.width - 2) * Mathf.Clamp01(tourTime / TourSeconds), 2), InterfaceAccent);
    }

    private void DrawReadingCard(float width, float height)
    {
        float cardWidth = Mathf.Min(440, width - 36);
        float textWidth = cardWidth - 50;
        if (lastCardCopy != CardBody || lastCardWidth != textWidth)
        {
            lastCardCopy = CardBody;
            lastCardWidth = textWidth;
            wrappedCardCopy = WrapCard(CardBody, textWidth);
        }
        var body = new GUIContent(wrappedCardCopy);
        float bodyHeight = cardText.CalcHeight(body, textWidth);
        float visibleBody = Mathf.Min(bodyHeight, height * 0.33f);
        var panel = new Rect(18, height - visibleBody - 138, cardWidth, visibleBody + 72);
        DrawInterfacePanel(panel);
        GUI.Label(new Rect(panel.x + 16, panel.y + 12, panel.width - 88, 30), CardTitle, interfaceSection);
        GUI.Label(new Rect(panel.xMax - 70, panel.y + 17, 56, 22), "E 收起", interfaceCaption);
        var viewport = new Rect(panel.x + 16, panel.y + 49, panel.width - 28, visibleBody + 5);
        var content = new Rect(0, 0, panel.width - 50, bodyHeight + 5);
        cardScroll = GUI.BeginScrollView(viewport, cardScroll, content, false, false);
        GUI.Label(new Rect(0, 0, content.width, bodyHeight), body, cardText);
        GUI.EndScrollView();
    }

    private string WrapCard(string copy, float width)
    {
        const string noLineStart = "，。！？：；、）》」』】％,.!?;:%)]";
        var result = new System.Text.StringBuilder();
        string line = "";
        for (int i = 0; i < copy.Length;)
        {
            int start = i++;
            while (i < copy.Length && noLineStart.IndexOf(copy[i]) >= 0) i++;
            string group = copy.Substring(start, i - start);
            if (line.Length > 0 && cardText.CalcSize(new GUIContent(line + group)).x > width)
            {
                result.AppendLine(line);
                line = "";
            }
            line += group;
        }
        return result.Append(line).ToString();
    }

    private void DrawControlHint(float width, float height)
    {
        string hint = "WASD 移动   鼠标转向   E 说明   Esc 菜单";
        if (DemoActive) hint = "Esc 结束演示   F9 隐藏界面";
        else if (neuralView) hint = "X 返回场景   Esc 菜单";
        else if (trackingNautilus) hint = "N 返回漫游   Esc 菜单";
        else if (automatic) hint = "T 结束导览   E 说明   Esc 菜单";
        else if (overlook) hint = "O 返回漫游   V 切换天气   Esc 菜单";
        else if (route.points.Length > PavilionStation && Vector3.Distance(transform.position, route.points[PavilionStation].position) < 7f)
            hint = "O 观景台俯瞰   V 切换天气   Esc 菜单";
        else if (!IsLocked) hint = "右键进入漫游   Esc 菜单";
        float hintWidth = Mathf.Min(width - 36, interfaceCaption.CalcSize(new GUIContent(hint)).x + 32);
        var panel = new Rect(18, height - 51, hintWidth, 33);
        DrawInterfacePanel(panel);
        GUI.Label(new Rect(panel.x + 16, panel.y + 5, panel.width - 32, 25), hint, interfaceCaption);
    }

    private void DrawInterfaceMenu(Rect area)
    {
        DrawInterfacePanel(area);
        GUI.Label(new Rect(area.x + 18, area.y + 13, area.width - 90, 34), "探索山海", interfaceTitle);
        if (DrawInterfaceButton(new Rect(area.xMax - 55, area.y + 13, 38, 34), "×")) CloseInterfaceMenu();
        float tabWidth = (area.width - 42) * 0.5f;
        if (DrawInterfaceButton(new Rect(area.x + 16, area.y + 61, tabWidth, 37), "观景路线", !showControlHelp))
            showControlHelp = false;
        if (DrawInterfaceButton(new Rect(area.x + 26 + tabWidth, area.y + 61, tabWidth, 37), "操作说明", showControlHelp))
            showControlHelp = true;

        var viewport = new Rect(area.x + 16, area.y + 111, area.width - 32, area.height - 259);
        if (showControlHelp) DrawControlHelp(viewport);
        else DrawRouteList(viewport);

        float toolsTop = area.yMax - 135;
        float halfWidth = (area.width - 42) * 0.5f;
        if (DrawInterfaceButton(new Rect(area.x + 16, toolsTop, halfWidth, 37), automatic ? "结束导览" : "自动导览")) ToggleTour();
        if (DrawInterfaceButton(new Rect(area.x + 26 + halfWidth, toolsTop, halfWidth, 37), overlook ? "离开俯瞰" : "全景俯瞰")) ToggleOverlook();
        if (DrawInterfaceButton(new Rect(area.x + 16, toolsTop + 45, halfWidth, 37), "切换天气")) CycleWeather();
        if (DrawInterfaceButton(new Rect(area.x + 26 + halfWidth, toolsTop + 45, halfWidth, 37), showCard ? "收起说明" : "查看说明"))
        {
            showCard = !showCard;
            CloseInterfaceMenu();
        }
        if (DrawInterfaceButton(new Rect(area.x + 16, area.yMax - 45, halfWidth, 31), "收起菜单 · Esc")) CloseInterfaceMenu();
        if (DrawInterfaceButton(new Rect(area.x + 26 + halfWidth, area.yMax - 45, halfWidth, 31), "退出游戏"))
            exitStarted = Time.unscaledTime;
    }

    private void DrawRouteList(Rect viewport)
    {
        var content = new Rect(0, 0, viewport.width - 18, route.points.Length * 43);
        routeScroll = GUI.BeginScrollView(viewport, routeScroll, content, false, false);
        for (int i = 0; i < route.points.Length; i++)
        {
            if (!DrawInterfaceButton(new Rect(0, i * 43, content.width, 37), $"{i + 1}  {route.points[i].name}", i == viewpoint)) continue;
            GoTo(i);
            CloseInterfaceMenu();
        }
        GUI.EndScrollView();
    }

    private void DrawControlHelp(Rect viewport)
    {
        var content = new Rect(0, 0, viewport.width - 18, 400);
        helpScroll = GUI.BeginScrollView(viewport, helpScroll, content, false, false);
        DrawControlRow(0, "WASD / 方向键", "行走", content.width);
        DrawControlRow(35, "鼠标", "转动视角", content.width);
        DrawControlRow(70, "Shift / 空格", "加速 / 跳跃", content.width);
        DrawControlRow(105, "左键 / E", "读取标记 / 说明", content.width);
        DrawControlRow(140, "1–8 / Home", "观景点 / 起点", content.width);
        DrawControlRow(175, "T / O", "导览 / 俯瞰", content.width);
        DrawControlRow(210, "N / X", "跟拍 / 神经剖视", content.width);
        DrawControlRow(245, "V / G", "天气 / 演示", content.width);
        DrawControlRow(280, "F9 / F12", "界面 / 截图", content.width);
        DrawControlRow(315, "Esc / 右键", "菜单 / 鼠标锁定", content.width);
        GUI.Label(new Rect(0, 360, content.width, 36), "对准场景中的青色标记，再点击读取。", interfaceCaption);
        GUI.EndScrollView();
    }

    private void DrawControlRow(float top, string keys, string action, float width)
    {
        GUI.Label(new Rect(0, top, 140, 30), keys, interfaceCaption);
        GUI.Label(new Rect(143, top, width - 143, 30), action, interfaceCaption);
    }

    private void CloseInterfaceMenu()
    {
        menuOpened = false;
        SetLocked(true);
    }

    private bool DrawInterfaceButton(Rect area, string text, bool selected = false)
    {
        bool hovering = area.Contains(Event.current.mousePosition);
        Color fill = selected ? new Color(0.23f, 0.43f, 0.49f, 0.72f) : new Color(0.20f, 0.32f, 0.41f, hovering ? 0.7f : 0.29f);
        DrawInterfaceTint(area, fill);
        if (selected) DrawInterfaceTint(new Rect(area.x, area.y, 2, area.height), InterfaceAccent);
        return GUI.Button(area, text, interfaceButton);
    }

    private void EnsureInterfaceStyles()
    {
        if (interfaceTitle != null) return;
        interfaceTitle = new GUIStyle(GUI.skin.label) { font = chinese, fontSize = 27, fontStyle = FontStyle.Normal };
        interfaceTitle.normal.textColor = InterfacePaper;
        interfaceSection = new GUIStyle(GUI.skin.label) { font = chinese, fontSize = 21 };
        interfaceSection.normal.textColor = InterfaceAccent;
        interfaceBody = new GUIStyle(GUI.skin.label) { font = chinese, fontSize = 18, wordWrap = true };
        interfaceBody.normal.textColor = InterfacePaper;
        cardText = new GUIStyle(interfaceBody) { wordWrap = false };
        interfaceCaption = new GUIStyle(GUI.skin.label) { font = chinese, fontSize = 16, wordWrap = true };
        interfaceCaption.normal.textColor = InterfaceMuted;
        interfaceButton = new GUIStyle(GUI.skin.label) { font = chinese, fontSize = 18, alignment = TextAnchor.MiddleCenter };
        interfaceButton.normal.textColor = InterfacePaper;
        interfaceButton.hover.textColor = Color.white;
        interfaceButton.active.textColor = InterfaceAccent;
    }

    private static void DrawInterfacePanel(Rect area)
    {
        DrawInterfaceTint(area, InterfaceInk);
        DrawInterfaceTint(new Rect(area.x, area.y, area.width, 1), InterfaceBorder);
        DrawInterfaceTint(new Rect(area.x, area.yMax - 1, area.width, 1), InterfaceBorder);
        DrawInterfaceTint(new Rect(area.x, area.y, 1, area.height), InterfaceBorder);
        DrawInterfaceTint(new Rect(area.xMax - 1, area.y, 1, area.height), InterfaceBorder);
    }

    private static void DrawInterfaceTint(Rect area, Color tint)
    {
        Color previous = GUI.color;
        GUI.color = tint;
        GUI.DrawTexture(area, Texture2D.whiteTexture);
        GUI.color = previous;
    }
}
