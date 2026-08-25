class LoveSimulator {
    constructor() {
        this.currentScreen = "start";
        this.currentScene = null;
        this.scenarioName = null;
        this.gameData = null;
        this.favorability = 50;
        this.choiceHistory = [];
        this.choiceInFlight = false;
        this.paused = false;
        this.focusBeforePause = null;
        this.rankingLoadId = 0;
        this.soundEnabled = true;
        this.bgmAudio = null;
        this.selectAudio = null;
        this.successAudio = null;

        this.initializeSounds();
        this.bindEvents();
        this.showScreen("start");
    }

    initializeSounds() {
        this.bgmAudio = new Audio("sounds/bgm.mp3");
        this.bgmAudio.loop = true;
        this.bgmAudio.volume = 0.3;

        this.selectAudio = new Audio("sounds/select.mp3");
        this.selectAudio.volume = 0.6;

        this.successAudio = new Audio("sounds/success.mp3");
        this.successAudio.volume = 0.6;
    }

    bindEvents() {
        document.addEventListener("click", (event) => this.handleClick(event));
        document.addEventListener("keydown", (event) => this.handleKeydown(event));
    }

    handleClick(event) {
        const eventTarget = event.target instanceof Element ? event.target : null;
        if (!eventTarget) {
            return;
        }

        const choice = eventTarget.closest(".choice-card");
        if (choice) {
            if (choice.dataset.action === "show-result") {
                this.showResultScreen();
            } else if (!choice.disabled) {
                this.playSelectSound();
                this.makeChoice(Number(choice.dataset.choiceIndex));
            }
            return;
        }

        const scenarioCard = eventTarget.closest(".scenario-card");
        if (scenarioCard) {
            this.startGame(scenarioCard.dataset.scenario);
            return;
        }

        const target = eventTarget.closest("button");
        if (!target) {
            return;
        }

        if (target.id === "show-ranking-button") {
            this.showRankingScreen();
        } else if (target.id === "back-to-main-button" || target.id === "back-to-main-result") {
            this.showScreen("start");
        } else if (target.id === "submit-ranking-button") {
            this.submitRanking();
        } else if (target.id === "restart-scenario" || target.id === "restart-game") {
            if (this.scenarioName) {
                this.hidePauseMenu();
                this.startGame(this.scenarioName);
            }
        } else if (target.id === "pause-button" || target.id === "resume-game") {
            this.togglePause();
        } else if (target.id === "back-to-main") {
            this.hidePauseMenu();
            this.showScreen("start");
        } else if (target.id === "sound-toggle-button") {
            this.toggleSound();
        } else if (target.classList.contains("tab-button")) {
            this.switchRankingTab(target.dataset.tab, target);
        }
    }

    handleKeydown(event) {
        const eventTarget = event.target instanceof Element ? event.target : null;
        if (eventTarget?.closest("input, textarea, select, [contenteditable='true']")) {
            return;
        }

        if (eventTarget?.classList.contains("tab-button")) {
            this.handleRankingTabKeydown(event, eventTarget);
            return;
        }

        if (this.paused && event.key === "Tab") {
            this.trapPauseFocus(event);
            return;
        }

        if (this.currentScreen === "game") {
            if (event.key === "Escape") {
                event.preventDefault();
                this.togglePause();
                return;
            }

            if (/^[1-9]$/.test(event.key) && !this.choiceInFlight && !this.paused) {
                const choice = document.querySelector(
                    `.choice-card[data-choice-index="${Number(event.key) - 1}"]:not(:disabled)`
                );
                if (choice) {
                    event.preventDefault();
                    choice.click();
                }
            }
        }

        if (
            this.currentScreen === "start" &&
            (event.key === "Enter" || event.key === " ")
        ) {
            const scenarioCard = eventTarget?.closest(".scenario-card");
            if (scenarioCard && eventTarget.tagName !== "BUTTON") {
                event.preventDefault();
                this.startGame(scenarioCard.dataset.scenario);
            }
        }
    }

    handleRankingTabKeydown(event, tabButton) {
        const tabs = [...document.querySelectorAll(".tab-button")];
        const currentIndex = tabs.indexOf(tabButton);
        const nextIndexByKey = {
            ArrowLeft: (currentIndex - 1 + tabs.length) % tabs.length,
            ArrowRight: (currentIndex + 1) % tabs.length,
            Home: 0,
            End: tabs.length - 1,
        };
        const nextIndex = nextIndexByKey[event.key];
        if (nextIndex === undefined) {
            return;
        }

        event.preventDefault();
        const nextTab = tabs[nextIndex];
        nextTab.focus();
        this.switchRankingTab(nextTab.dataset.tab, nextTab);
    }

    trapPauseFocus(event) {
        const focusableButtons = [
            ...document.querySelectorAll("#pause-menu button:not(:disabled)"),
        ];
        if (focusableButtons.length === 0) {
            return;
        }

        const currentIndex = focusableButtons.indexOf(document.activeElement);
        if (event.shiftKey && currentIndex <= 0) {
            event.preventDefault();
            focusableButtons.at(-1).focus();
        } else if (!event.shiftKey && currentIndex === focusableButtons.length - 1) {
            event.preventDefault();
            focusableButtons[0].focus();
        }
    }

    async fetchWithRetry(url, maxRetries = 3) {
        let delay = 500;
        for (let attempt = 1; attempt <= maxRetries; attempt += 1) {
            try {
                const response = await fetch(url);
                if (response.status !== 429 || attempt === maxRetries) {
                    return response;
                }
            } catch (error) {
                if (attempt === maxRetries) {
                    throw error;
                }
            }

            await new Promise((resolve) => setTimeout(resolve, delay));
            delay *= 2;
        }

        throw new Error("요청을 완료하지 못했습니다.");
    }

    async fetchScene(scenarioName, sceneId) {
        const response = await this.fetchWithRetry(`/api/${scenarioName}/${sceneId}`);
        if (!response.ok) {
            throw new Error("장면을 불러오지 못했습니다.");
        }
        return response.json();
    }

    async startGame(scenarioName) {
        if (!scenarioName || this.choiceInFlight) {
            return;
        }

        this.choiceInFlight = true;
        this.setLoading(true);
        this.playBGM();
        try {
            const gameData = await this.fetchScene(scenarioName, 1);
            this.scenarioName = scenarioName;
            this.gameData = gameData;
            this.currentScene = 1;
            this.favorability = 50;
            this.choiceHistory = [];
            this.hidePauseMenu();
            this.updateFavorabilityUI();
            this.showScreen("game");
            this.updateScene();
        } catch (error) {
            this.stopBGM();
            this.notify("게임을 시작할 수 없습니다. 잠시 후 다시 시도해주세요.");
        } finally {
            this.choiceInFlight = false;
            this.setLoading(false);
        }
    }

    async makeChoice(choiceIndex) {
        if (this.choiceInFlight || !this.gameData?.userCards) {
            return;
        }

        const choice = this.gameData.userCards[choiceIndex];
        if (!choice) {
            return;
        }

        const previousFavorability = this.favorability;
        const previousScene = this.currentScene;
        this.choiceInFlight = true;
        this.setChoiceButtonsDisabled(true);

        this.choiceHistory.push({
            scene: previousScene,
            choiceText: choice.text,
            favorabilityChange: choice.favorability,
        });
        this.favorability = Math.max(0, Math.min(100, this.favorability + choice.favorability));
        this.updateFavorabilityUI();
        this.currentScene = choice.nextSceneId;

        if (this.currentScene === 999) {
            this.choiceInFlight = false;
            this.showResultScreen();
            return;
        }

        try {
            this.gameData = await this.fetchScene(this.scenarioName, this.currentScene);
            this.updateScene();
        } catch (error) {
            this.choiceHistory.pop();
            this.favorability = previousFavorability;
            this.currentScene = previousScene;
            this.updateFavorabilityUI();
            this.setChoiceButtonsDisabled(false);
            this.notify("다음 장면을 불러오지 못했습니다. 다시 선택해주세요.");
        } finally {
            this.choiceInFlight = false;
        }
    }

    updateScene() {
        if (!this.gameData) {
            return;
        }

        document.getElementById("ai-line").textContent = this.gameData.aiLine || "";
        document.getElementById("scene-number").textContent = `Scene ${this.currentScene}`;
        document.getElementById("character-name").textContent = "상대방";

        const characterImage = document.getElementById("character-image");
        if (this.gameData.characterImage) {
            characterImage.src = this.gameData.characterImage;
        } else {
            characterImage.removeAttribute("src");
        }

        const moods = {
            happy: "😊",
            sad: "😢",
            angry: "😠",
            surprised: "😲",
            worried: "😟",
            frustrated: "😤",
            neutral: "😐",
            love: "😍",
        };
        document.getElementById("character-mood").textContent =
            moods[this.gameData.characterMood] || "😐";

        const choicesElement = document.getElementById("user-cards");
        choicesElement.replaceChildren();
        const choices = this.gameData.userCards || [];

        if (choices.length === 0) {
            const resultButton = document.createElement("button");
            resultButton.type = "button";
            resultButton.className = "choice-card";
            resultButton.dataset.action = "show-result";
            resultButton.textContent = "결과 보기";
            choicesElement.append(resultButton);
            return;
        }

        choices.forEach((choice, index) => {
            const card = document.createElement("button");
            card.type = "button";
            card.className = "choice-card";
            card.dataset.choiceIndex = String(index);
            card.setAttribute("aria-label", `${index + 1}번 선택지: ${choice.text}`);

            const number = document.createElement("span");
            number.className = "choice-card-number";
            number.textContent = String(index + 1);

            const text = document.createElement("span");
            text.className = "choice-text";
            text.textContent = choice.text;

            card.append(number, text);
            choicesElement.append(card);
        });
    }

    updateFavorabilityUI() {
        const value = String(this.favorability);
        document.getElementById("favorability-bar").style.width = `${value}%`;
        document.getElementById("favorability-score").textContent = value;
        document
            .querySelector(".favorability-bar-background")
            .setAttribute("aria-valuenow", value);
    }

    setChoiceButtonsDisabled(disabled) {
        document.querySelectorAll(".choice-card").forEach((button) => {
            button.disabled = disabled;
        });
    }

    showScreen(screenName) {
        const screenMapping = {
            start: "start-screen",
            game: "game-container",
            result: "result-screen",
            ranking: "ranking-screen",
        };
        const target = document.getElementById(screenMapping[screenName]);
        if (!target) {
            return;
        }

        if (screenName !== "game") {
            this.stopBGM();
        }
        if (screenName !== "result") {
            this.stopSuccessSound();
        }
        if (screenName !== "game") {
            this.hidePauseMenu();
        }

        document.querySelectorAll(".screen").forEach((screen) => {
            screen.classList.toggle("active", screen === target);
        });
        this.currentScreen = screenName;
    }

    async showRankingScreen() {
        this.showScreen("ranking");
        const activeTab = document.querySelector(".tab-button.active");
        await this.loadRankingsByTab(activeTab?.dataset.tab || "all");
    }

    async switchRankingTab(tab, button) {
        document.querySelectorAll(".tab-button").forEach((tabButton) => {
            const isActive = tabButton === button;
            tabButton.classList.toggle("active", isActive);
            tabButton.setAttribute("aria-selected", String(isActive));
        });
        document
            .getElementById("ranking-panel")
            .setAttribute("aria-labelledby", button.id);
        await this.loadRankingsByTab(tab);
    }

    async loadRankingsByTab(tab) {
        const rankingItems = document.getElementById("ranking-items");
        const loadId = ++this.rankingLoadId;
        rankingItems.replaceChildren();

        try {
            const response = await this.fetchWithRetry("/api/rankings");
            if (!response.ok) {
                throw new Error("랭킹을 불러오지 못했습니다.");
            }
            const rankings = await response.json();
            if (loadId !== this.rankingLoadId) {
                return;
            }
            const filteredRankings =
                tab === "all"
                    ? rankings
                    : rankings.filter((ranking) => ranking.scenario_name === tab);

            if (filteredRankings.length === 0) {
                const empty = document.createElement("p");
                empty.className = "empty-ranking-message";
                empty.textContent = "아직 등록된 랭킹이 없습니다.";
                rankingItems.append(empty);
                return;
            }

            filteredRankings.forEach((ranking, index) => {
                const item = document.createElement("div");
                item.className = "ranking-item";
                item.setAttribute("role", "listitem");
                const values = [
                    tab === "all" ? ranking.rank : index + 1,
                    ranking.nickname,
                    ranking.scenario_title,
                    ranking.score,
                ];
                const classNames = ["rank", "name", "scenario", "score"];
                values.forEach((value, valueIndex) => {
                    const cell = document.createElement("span");
                    cell.className = classNames[valueIndex];
                    cell.textContent = String(value);
                    item.append(cell);
                });
                rankingItems.append(item);
            });
        } catch (error) {
            if (loadId !== this.rankingLoadId) {
                return;
            }
            const message = document.createElement("p");
            message.className = "empty-ranking-message";
            message.textContent = "랭킹을 불러오지 못했습니다.";
            rankingItems.append(message);
        }
    }

    showResultScreen() {
        this.showScreen("result");
        document.getElementById("final-score").textContent = String(this.favorability);
        document
            .getElementById("score-ring-fill")
            .setAttribute("stroke-dasharray", `${this.favorability}, 100`);

        const scoreCircle = document.getElementById("score-circle");
        scoreCircle.setAttribute("aria-label", `최종 점수 ${this.favorability}점`);
        scoreCircle.classList.remove("perfect", "great", "good", "poor");
        scoreCircle.classList.add(
            this.favorability >= 80
                ? "perfect"
                : this.favorability >= 60
                    ? "great"
                    : this.favorability >= 40
                        ? "good"
                        : "poor"
        );

        const advice =
            this.favorability >= 80
                ? "훌륭한 선택이었습니다!"
                : this.favorability >= 60
                    ? "좋은 선택들이었어요!"
                    : this.favorability >= 40
                        ? "조금 더 신중한 선택이 필요해요."
                        : "다음에는 더 나은 선택을 해보세요.";
        document.getElementById("final-advice").textContent = advice;
        this.analyzeChoices();
        document.getElementById("nickname-input").value = "";
        this.playSuccessSound();
    }

    analyzeChoices() {
        const bestText = document.getElementById("best-choice-text");
        const bestScore = document.getElementById("best-choice-score");
        const worstText = document.getElementById("worst-choice-text");
        const worstScore = document.getElementById("worst-choice-score");

        if (this.choiceHistory.length === 0) {
            bestText.textContent = "선택 기록이 없습니다.";
            bestScore.textContent = "0점";
            worstText.textContent = "선택 기록이 없습니다.";
            worstScore.textContent = "0점";
            return;
        }

        const best = this.choiceHistory.reduce((currentBest, choice) =>
            choice.favorabilityChange > currentBest.favorabilityChange
                ? choice
                : currentBest
        );
        const worst = this.choiceHistory.reduce((currentWorst, choice) =>
            choice.favorabilityChange < currentWorst.favorabilityChange
                ? choice
                : currentWorst
        );

        bestText.textContent = `“${best.choiceText}”`;
        bestScore.textContent = `${best.favorabilityChange >= 0 ? "+" : ""}${best.favorabilityChange}점`;
        worstText.textContent = `“${worst.choiceText}”`;
        worstScore.textContent = `${worst.favorabilityChange >= 0 ? "+" : ""}${worst.favorabilityChange}점`;
    }

    async submitRanking() {
        const input = document.getElementById("nickname-input");
        const button = document.getElementById("submit-ranking-button");
        const nickname = input.value;
        if (nickname !== nickname.trim()) {
            this.notify("닉네임의 앞뒤 공백은 사용할 수 없습니다.");
            input.focus();
            return;
        }
        if (!/^[가-힣a-zA-Z0-9_ ]{2,12}$/.test(nickname)) {
            this.notify("닉네임은 2~12자의 한글, 영문, 숫자, 밑줄, 공백만 사용할 수 있습니다.");
            input.focus();
            return;
        }
        if (!this.scenarioName) {
            this.notify("시나리오 정보가 없습니다. 게임을 다시 시작해주세요.");
            return;
        }

        const label = button.querySelector("span");
        const originalLabel = label.textContent;
        button.disabled = true;
        label.textContent = "등록 중...";

        try {
            const response = await fetch("/api/rankings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    nickname,
                    score: this.favorability,
                    scenario_name: this.scenarioName,
                    choices_count: this.choiceHistory.length,
                }),
            });
            let payload;
            try {
                payload = await response.json();
            } catch {
                throw new Error("랭킹 등록에 실패했습니다.");
            }
            if (!response.ok) {
                throw new Error(
                    typeof payload?.message === "string"
                        ? payload.message
                        : "랭킹 등록에 실패했습니다."
                );
            }
            if (!Number.isInteger(payload?.rank)) {
                throw new Error("랭킹 등록에 실패했습니다.");
            }

            this.notify(`랭킹에 등록되었습니다! (${payload.rank}위)`);
            await this.showRankingScreen();
        } catch (error) {
            this.notify(error.message || "랭킹 등록에 실패했습니다.");
        } finally {
            button.disabled = false;
            label.textContent = originalLabel;
        }
    }

    togglePause() {
        if (this.currentScreen !== "game") {
            return;
        }
        const pauseMenu = document.getElementById("pause-menu");
        const gameContent = document.querySelector("#game-container .game-content");
        this.paused = !this.paused;
        pauseMenu.classList.toggle("hidden", !this.paused);
        gameContent.inert = this.paused;

        if (this.paused) {
            this.focusBeforePause = document.activeElement;
            document.getElementById("resume-game").focus();
        } else {
            this.focusBeforePause?.focus();
            this.focusBeforePause = null;
        }
    }

    hidePauseMenu() {
        const pauseMenu = document.getElementById("pause-menu");
        pauseMenu?.classList.add("hidden");
        const gameContent = document.querySelector("#game-container .game-content");
        if (gameContent) {
            gameContent.inert = false;
        }
        this.paused = false;
        this.focusBeforePause = null;
    }

    toggleSound() {
        this.setSoundEnabled(!this.soundEnabled);
        if (this.soundEnabled && this.currentScreen === "game") {
            this.playBGM();
        } else if (!this.soundEnabled) {
            this.stopAllSounds();
        }
    }

    setSoundEnabled(enabled) {
        this.soundEnabled = enabled;
        document.querySelector("#sound-toggle-button span").textContent = enabled
            ? "🔊"
            : "🔇";
    }

    playBGM() {
        if (this.soundEnabled) {
            this.bgmAudio.play().catch(() => {
                this.setSoundEnabled(false);
            });
        }
    }

    stopBGM() {
        this.bgmAudio.pause();
        this.bgmAudio.currentTime = 0;
    }

    playSelectSound() {
        if (this.soundEnabled) {
            this.selectAudio.currentTime = 0;
            this.selectAudio.play().catch(() => {});
        }
    }

    playSuccessSound() {
        if (this.soundEnabled) {
            this.successAudio.currentTime = 0;
            this.successAudio.play().catch(() => {});
        }
    }

    stopSuccessSound() {
        this.successAudio.pause();
        this.successAudio.currentTime = 0;
    }

    stopAllSounds() {
        this.stopBGM();
        this.selectAudio.pause();
        this.selectAudio.currentTime = 0;
        this.stopSuccessSound();
    }

    setLoading(isLoading) {
        document.getElementById("loading-screen").classList.toggle("hidden", !isLoading);
    }

    notify(message) {
        window.alert(message);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    window.loveSimulator = new LoveSimulator();
});
