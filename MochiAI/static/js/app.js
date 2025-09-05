class VoiceChatApp {
    constructor() {
        this.mediaRecorder = null;
        this.audioChunks = [];
        this.isRecording = false;
        this.currentAudio = null; // Track currently playing audio
        this.audioContext = null; // Audio context for autoplay
        this.audioEnabled = false; // Track if audio is enabled
        
        this.useOptimizedPipeline = false;
        // Voice Activity Detection
        this.isListening = false;
        this.vadEnabled = false;
        this.analyser = null;
        this.microphone = null;
        this.vadThreshold = 50; // Adjustable threshold
        this.vadSensitivity = 3; // How many consecutive frames above threshold
        this.vadFrameCount = 0;
        this.vadCheckInterval = null;
        this.silenceTimeout = null;
        this.silenceDelay = 1500; // ms of silence before stopping recording
        this.isProcessingAudio = false;
        
        this.initializeElements();
        this.checkServerConnection();
        this.setupEventListeners();
        this.hideVoiceControls();
    }

// Add comments explaining the various audio states:
// - isRecording: MediaRecorder is actively capturing
// - isProcessingAudio: Server is handling audio data
// - currentAudio: Tracks playback to prevent overlapping responses
// - audioEnabled: Whether autoplay permissions are granted

    initializeElements() {
        this.serverStatus = document.getElementById('serverStatus');
        this.statusIndicator = document.getElementById('statusIndicator');
        this.startBtn = document.getElementById('startBtn');
        this.chatContainer = document.getElementById('chatContainer');
        this.chatMessages = document.getElementById('chatMessages');
        this.recordBtn = document.getElementById('recordBtn');
        this.status = document.getElementById('status');
        this.voiceControls = document.getElementById('voiceControls');
        
        // Create voice activation toggle
        this.createVoiceActivationControls();
    }

    createVoiceActivationControls() {
        // Create container for voice activation controls
        const vadContainer = document.createElement('div');
        vadContainer.className = 'voice-activation-controls';
        vadContainer.style.cssText = `
            margin: 20px 0;
            padding: 15px;
            background: #f8f9fa;
            border-radius: 10px;
            text-align: center;
            display: none;
        `;

        // Toggle switch for voice activation
        const toggleContainer = document.createElement('div');
        toggleContainer.style.cssText = `
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 10px;
            margin-bottom: 10px;
        `;

        const toggleLabel = document.createElement('label');
        toggleLabel.textContent = 'Hands-Free Mode:';
        toggleLabel.style.cssText = `
            font-weight: 500;
            color: #333;
        `;

        this.vadToggle = document.createElement('input');
        this.vadToggle.type = 'checkbox';
        this.vadToggle.style.cssText = `
            width: 40px;
            height: 20px;
            cursor: pointer;
        `;

        // Sensitivity slider
        const sensitivityContainer = document.createElement('div');
        sensitivityContainer.style.cssText = `
            margin: 10px 0;
        `;

        const sensitivityLabel = document.createElement('label');
        sensitivityLabel.textContent = 'Sensitivity:';
        sensitivityLabel.style.cssText = `
            display: block;
            margin-bottom: 5px;
            font-size: 14px;
            color: #666;
        `;

        this.sensitivitySlider = document.createElement('input');
        this.sensitivitySlider.type = 'range';
        this.sensitivitySlider.min = '20';
        this.sensitivitySlider.max = '100';
        this.sensitivitySlider.value = '50';
        this.sensitivitySlider.style.cssText = `
            width: 200px;
        `;

        this.sensitivityValue = document.createElement('span');
        this.sensitivityValue.textContent = '50';
        this.sensitivityValue.style.cssText = `
            margin-left: 10px;
            font-weight: 500;
        `;

        // Volume indicator
        this.volumeIndicator = document.createElement('div');
        this.volumeIndicator.style.cssText = `
            width: 200px;
            height: 8px;
            background: #ddd;
            border-radius: 4px;
            margin: 10px auto;
            overflow: hidden;
        `;

        this.volumeBar = document.createElement('div');
        this.volumeBar.style.cssText = `
            height: 100%;
            width: 0%;
            background: linear-gradient(90deg, #28a745, #ffc107, #dc3545);
            transition: width 0.1s ease;
        `;

        // Assemble controls
        toggleContainer.appendChild(toggleLabel);
        toggleContainer.appendChild(this.vadToggle);
        
        sensitivityContainer.appendChild(sensitivityLabel);
        sensitivityContainer.appendChild(this.sensitivitySlider);
        sensitivityContainer.appendChild(this.sensitivityValue);
        
        this.volumeIndicator.appendChild(this.volumeBar);
        
        vadContainer.appendChild(toggleContainer);
        vadContainer.appendChild(sensitivityContainer);
        vadContainer.appendChild(this.volumeIndicator);

        // Add event listeners
        this.vadToggle.addEventListener('change', () => this.toggleVoiceActivation());
        this.sensitivitySlider.addEventListener('input', (e) => {
            this.vadThreshold = parseInt(e.target.value);
            this.sensitivityValue.textContent = e.target.value;
        });

        // Insert into DOM
        this.vadContainer = vadContainer;
        document.querySelector('.container').insertBefore(vadContainer, this.chatContainer);
    }

    hideVoiceControls() {
        // Hide the browser voice controls since we're using server-side TTS
        if (this.voiceControls) {
            this.voiceControls.style.display = 'none';
        }
    }

    async checkServerConnection() {
        try {
            const response = await fetch('/health');
            const data = await response.json();
            
            if (response.ok && data.status === 'Server is running') {
                this.updateServerStatus('✅ Server connected', 'connected');
                this.showStartButton();
                console.log('Server health check:', data);
            } else {
                throw new Error('Server not ready');
            }
        } catch (error) {
            console.error('Server connection failed:', error);
            this.updateServerStatus('❌ Server connection failed', 'error');
            
            // Retry connection
            setTimeout(() => this.checkServerConnection(), 3000);
        }
    }

    updateServerStatus(message, status) {
        this.serverStatus.innerHTML = `<strong>${message}</strong>`;
        this.statusIndicator.textContent = status === 'connected' ? '✅' : 
                                         status === 'error' ? '❌' : '⏳';
    }

    showStartButton() {
        this.startBtn.style.display = 'block';
        this.startBtn.textContent = '🎤 Start Voice Chat (Enable Audio)';
        this.startBtn.style.background = 'linear-gradient(135deg, #28a745, #20c997)';
        this.startBtn.style.padding = '15px 30px';
        this.startBtn.style.fontSize = '16px';
    }

    setupEventListeners() {
        this.startBtn.addEventListener('click', () => this.startVoiceChat());
        this.recordBtn.addEventListener('mousedown', (e) => {
            e.preventDefault();
            this.startRecording();
        });
        this.recordBtn.addEventListener('mouseup', (e) => {
            e.preventDefault();
            this.stopRecording();
        });
        this.recordBtn.addEventListener('touchstart', (e) => {
            e.preventDefault();
            this.startRecording();
        });
        this.recordBtn.addEventListener('touchend', (e) => {
            e.preventDefault();
            this.stopRecording();
        });
        
        // Prevent context menu on long press
        this.recordBtn.addEventListener('contextmenu', (e) => e.preventDefault());
    }

    async startVoiceChat() {
        try {
            // Request microphone with optimal settings for voice detection
            const stream = await navigator.mediaDevices.getUserMedia({ 
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true,
                    sampleRate: 44100,
                    channelCount: 1,
                    // Request higher quality for better voice detection
                    sampleSize: 16
                }
            });
            
            console.log('Microphone access granted');
            console.log('Audio tracks:', stream.getAudioTracks().map(t => ({
                label: t.label,
                enabled: t.enabled,
                settings: t.getSettings()
            })));
            
            // Store the stream for voice activation
            this.audioStream = stream;
            
            // Set up audio context immediately
            await this.enableAudioContext();
            
            // Test autoplay capability
            await this.testAutoplay();
            
            this.startBtn.style.display = 'none';
            this.chatContainer.style.display = 'block';
            this.vadContainer.style.display = 'block';
            this.updateStatus('Voice chat ready! Try the hands-free mode or hold the microphone button.');
            
            // Initialize MediaRecorder with better settings
            const mimeTypes = [
                'audio/webm;codecs=opus',
                'audio/webm',
                'audio/mp4',
                'audio/ogg;codecs=opus'
            ];
            
            let selectedMimeType = null;
            for (const mimeType of mimeTypes) {
                if (MediaRecorder.isTypeSupported(mimeType)) {
                    selectedMimeType = mimeType;
                    break;
                }
            }
            
            console.log('Using MediaRecorder mime type:', selectedMimeType);
            
            this.mediaRecorder = new MediaRecorder(stream, {
                mimeType: selectedMimeType,
                audioBitsPerSecond: 128000  // Higher bitrate for better quality
            });
            
            this.mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0) {
                    this.audioChunks.push(event.data);
                    console.log('Audio chunk received:', event.data.size, 'bytes');
                }
            };
            
            this.mediaRecorder.onstop = () => {
                console.log('MediaRecorder stopped, processing audio...');
                if (!this.isProcessingAudio) {
                    this.processAudio();
                }
            };
            
            // Set up voice activation detection with better configuration
            this.setupVoiceActivation(stream);
            
        } catch (error) {
            console.error('Microphone access failed:', error);
            this.updateStatus('Microphone access denied. Please allow microphone access and refresh the page.');
            
            // Provide more specific error messages
            if (error.name === 'NotAllowedError') {
                this.updateStatus('Microphone permission denied. Please click the microphone icon in your browser and allow access.');
            } else if (error.name === 'NotFoundError') {
                this.updateStatus('No microphone found. Please connect a microphone and try again.');
            } else if (error.name === 'NotReadableError') {
                this.updateStatus('Microphone is being used by another application. Please close other apps and try again.');
            }
        }
    }

    setupVoiceActivation(stream) {
        // Create audio context for voice detection
        this.vadAudioContext = new (window.AudioContext || window.webkitAudioContext)();
        this.analyser = this.vadAudioContext.createAnalyser();
        this.microphone = this.vadAudioContext.createMediaStreamSource(stream);
        
        this.analyser.fftSize = 256;
        this.microphone.connect(this.analyser);
        
        console.log('✓ Voice activation detection ready');
    }

    toggleVoiceActivation() {
        if (this.vadToggle.checked) {
            this.enableVoiceActivation();
        } else {
            this.disableVoiceActivation();
        }
    }

    enableVoiceActivation() {
        if (!this.analyser || this.vadEnabled) return;
        
        this.vadEnabled = true;
        this.isListening = true;
        this.recordBtn.style.display = 'none'; // Hide manual button
        this.updateStatus('🎤 Hands-free mode enabled - just start speaking!');
        
        // Start monitoring audio levels
        this.startVoiceDetection();
        
        console.log('✓ Voice activation enabled');
    }

    disableVoiceActivation() {
        if (!this.vadEnabled) return;
        
        this.vadEnabled = false;
        this.isListening = false;
        this.recordBtn.style.display = 'block'; // Show manual button
        
        if (this.vadCheckInterval) {
            clearInterval(this.vadCheckInterval);
            this.vadCheckInterval = null;
        }
        
        if (this.silenceTimeout) {
            clearTimeout(this.silenceTimeout);
            this.silenceTimeout = null;
        }
        
        // Stop any active recording
        if (this.isRecording) {
            this.stopRecording();
        }
        
        this.updateStatus('Manual mode - hold the microphone button to speak.');
        console.log('✓ Voice activation disabled');
    }

    startVoiceDetection() {
        /**
         * VOICE ACTIVATION DETECTION ALGORITHM:
         * 
         * 1. CONTINUOUS MONITORING: Analyzes audio frequency data every 100ms
         * 2. THRESHOLD DETECTION: Compares average volume against user-set threshold
         * 3. CONSECUTIVE FRAME COUNTING: Requires multiple frames above threshold to start recording
         * (prevents false triggers from background noise/clicks)
         * 4. SILENCE DETECTION: starts countdown timer when volume drops below threshold 
         * 5. AUTO-STOP: Stops recording after sustained silence period
         * 
         * KEY VARIABLES:
         * - vadThreshold: Volume level that constitutes "speech" (user adjustable)
         * - vadSensitivity: How many consecutive frames needed to trigger recording
         * - vadFrameCount: Running counter for frames above threshold
         * - silenceTimeout: Timer for stopping recording during quiet periods
         * - silenceDelay: How long to wait during silence before stopping (1500ms)
         * 
         * PREVENTING FALSE TRIGGERS:
         * - Consecutive frame requirement filters out brief noise spikes
         * - Adjustable sensitivity lets user tune for their environment
         * - Silence timeout prevents endless recordings from background noise
         */


        const bufferLength = this.analyser.frequencyBinCount;
        const dataArray = new Uint8Array(bufferLength);
        
        this.vadCheckInterval = setInterval(() => {
            if (!this.vadEnabled || this.isProcessingAudio) return;
            
            this.analyser.getByteFrequencyData(dataArray);
            
            // Calculate average volume
            let sum = 0;
            for (let i = 0; i < bufferLength; i++) {
                sum += dataArray[i];
            }
            const average = sum / bufferLength;
            
            // Update volume indicator
            this.volumeBar.style.width = `${Math.min(average * 2, 100)}%`;
            
            // Voice activity detection logic
            if (average > this.vadThreshold) {
                this.vadFrameCount++;
                
                // Start recording if we detect speech
                if (this.vadFrameCount >= this.vadSensitivity && !this.isRecording) {
                    this.startRecording();
                }
                
                // Clear silence timeout if we're still hearing sound
                if (this.silenceTimeout) {
                    clearTimeout(this.silenceTimeout);
                    this.silenceTimeout = null;
                }
            } else {
                this.vadFrameCount = 0;
                
                // Start silence timeout if we're recording
                if (this.isRecording && !this.silenceTimeout) {
                    this.silenceTimeout = setTimeout(() => {
                        if (this.isRecording) {
                            this.stopRecording();
                        }
                    }, this.silenceDelay);
                }
            }
        }, 100); // Check every 100ms - balance between responsiveness and CPU usage
    }

    async testAutoplay() {
        // Test if autoplay actually works by playing a silent audio
        try {
            const testAudio = new Audio('data:audio/wav;base64,UklGRnoGAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQoGAACBhYqFbF1fdJivrJBhNjVgodDbq2EcBj+a2/LDciUFLIHO8tiJNwgZaLvt559NEAxQp+PwtmMcBjiR1/LMeSwFJHfH8N2QQAoUXrTp66hVFApGn+DyvmEcBz2Z3vLQeSsFJHPB9d+UQgoOWK/l76NHFg5ClOL1uWEbCCOTyPTd');
            
            testAudio.volume = 0.01; // Very quiet
            const playResult = await testAudio.play();
            
            console.log('✓ Autoplay test successful - audio should work automatically');
            this.audioEnabled = true;
            
        } catch (error) {
            console.log('⚠ Autoplay test failed:', error.message);
            this.audioEnabled = false; // Will fall back to manual buttons
        }
    }

    async enableAudioContext() {
        // Create and resume audio context to enable autoplay
        try {
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            
            if (this.audioContext.state === 'suspended') {
                await this.audioContext.resume();
            }
            
            // Play a very short silent sound to establish audio permission
            const oscillator = this.audioContext.createOscillator();
            const gainNode = this.audioContext.createGain();
            
            oscillator.connect(gainNode);
            gainNode.connect(this.audioContext.destination);
            
            gainNode.gain.setValueAtTime(0, this.audioContext.currentTime);
            oscillator.frequency.setValueAtTime(440, this.audioContext.currentTime);
            
            oscillator.start(this.audioContext.currentTime);
            oscillator.stop(this.audioContext.currentTime + 0.01);
            
            this.audioEnabled = true;
            console.log('✓ Audio context established - autoplay enabled');
            
        } catch (error) {
            console.log('Could not establish audio context:', error);
            this.audioEnabled = false;
        }
    }

    startRecording() {
        if (!this.mediaRecorder || this.isRecording || this.isProcessingAudio) return;
        
        // Enable audio context on first recording if not already enabled
        if (!this.audioEnabled) {
            this.enableAudioContext();
        }
        
        // Stop any currently playing audio
        if (this.currentAudio) {
            this.currentAudio.pause();
            this.currentAudio.currentTime = 0;
            this.currentAudio = null;
        }
        
        this.audioChunks = [];
        this.isRecording = true;
        this.recordBtn.classList.add('recording');
        
        if (this.vadEnabled) {
            this.updateStatus('🎤 Listening... (speak now)');
        } else {
            this.updateStatus('🎤 Recording... (release to send)');
        }
        
        this.mediaRecorder.start();
        console.log('🎤 Recording started');
    }

    stopRecording() {
        if (!this.mediaRecorder || !this.isRecording) return;
        
        this.isRecording = false;
        this.recordBtn.classList.remove('recording');
        
        if (this.vadEnabled) {
            this.updateStatus('📤 Processing speech...');
        } else {
            this.updateStatus('📤 Processing audio...');
        }
        
        // Clear any silence timeout
        if (this.silenceTimeout) {
            clearTimeout(this.silenceTimeout);
            this.silenceTimeout = null;
        }
        
        this.mediaRecorder.stop();
        console.log('🎤 Recording stopped');
    }

    async processAudioOptimized() {
        if (this.audioChunks.length === 0 || this.isProcessingAudio) {
            if (this.vadEnabled) {
                this.updateStatus('🎤 Hands-free mode - just start speaking!');
            }
            return;
        }

        this.isProcessingAudio = true;
        const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
        
        try {
            console.log('🚀 Starting OPTIMIZED voice processing...');
            const startTime = performance.now();
            
            // Use the new optimized endpoint
            this.updateStatus('🔄 Processing with optimized pipeline...');
            
            const formData = new FormData();
            formData.append('file', audioBlob, 'audio.webm');
            
            const response = await fetch('/voice-complete', {
                method: 'POST',
                body: formData
            });
            
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.error || 'Optimized processing failed');
            }
            
            // Get transcription from headers if available
            const transcribedText = response.headers.get('X-Transcribed-Text');
            if (transcribedText) {
                console.log('📝 Transcribed:', transcribedText);
                this.addMessageToChat('user', transcribedText);
            }
            
            // Get the AI response text (you might need to parse this differently)
            // For now, we'll use a placeholder since the audio response doesn't include the text
            const aiResponseText = "AI response processed through optimized pipeline";
            this.addMessageToChat('ai', aiResponseText);
            
            // Get and play audio response directly
            const audioData = await response.blob();
            const audioUrl = URL.createObjectURL(audioData);
            
            const audio = new Audio(audioUrl);
            this.currentAudio = audio;
            audio.preload = 'auto';
            audio.volume = 0.8;
            
            const endTime = performance.now();
            const totalTime = endTime - startTime;
            console.log(`✅ OPTIMIZED processing completed in ${totalTime.toFixed(0)} ms`);
            
            // Play audio
            if (this.audioEnabled && this.audioContext && this.audioContext.state === 'running') {
                await new Promise((resolve, reject) => {
                    audio.onended = () => {
                        URL.revokeObjectURL(audioUrl);
                        this.currentAudio = null;
                        resolve();
                    };
                    
                    audio.onerror = (e) => {
                        console.error('Audio playback error:', e);
                        URL.revokeObjectURL(audioUrl);
                        this.currentAudio = null;
                        reject(new Error('Audio playback failed'));
                    };
                    
                    audio.play()
                        .then(() => console.log('✅ Optimized audio playback started'))
                        .catch(reject);
                });
            } else {
                this.handleAutoplayBlocked(audio, audioUrl);
            }
            
            if (this.vadEnabled) {
                this.updateStatus('🎤 Optimized mode - ready for your next question!');
            } else {
                this.updateStatus('Ready for next message (optimized). Hold microphone to speak.');
            }
            
        } catch (error) {
            console.error('Optimized processing error:', error);
            this.updateStatus(`❌ Optimized Error: ${error.message}`);
            if (this.vadEnabled) {
                setTimeout(() => this.updateStatus('🎤 Hands-free mode - try speaking again!'), 3000);
            }
        } finally {
            this.isProcessingAudio = false;
        }
    }

    toggleProcessingMode() {
        if (!this.useOptimizedPipeline) {
            this.useOptimizedPipeline = true;
            console.log('🚀 Switched to OPTIMIZED pipeline');
            this.updateStatus('Switched to optimized pipeline mode');
        } else {
            this.useOptimizedPipeline = false;
            console.log('📚 Switched to STANDARD pipeline');
            this.updateStatus('Switched to standard pipeline mode');
        }
    }

    async processAudio() {
        // Add toggle check at the beginning
        if (this.useOptimizedPipeline) {
            return this.processAudioOptimized();
        }
        
        if (this.audioChunks.length === 0 || this.isProcessingAudio) {
            if (this.vadEnabled) {
                this.updateStatus('🎤 Hands-free mode - just start speaking!');
            }
            return;
        }

        this.isProcessingAudio = true;
        const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
        
        try {
            console.log('📚 Starting STANDARD voice processing...');
            const startTime = performance.now();
            
            // Step 1: Transcribe audio
            this.updateStatus('🔄 Understanding speech...');
            const transcribeStart = performance.now();
            const transcription = await this.transcribeAudio(audioBlob);
            const transcribeEnd = performance.now();
            console.log(`📝 Transcription took ${transcribeEnd - transcribeStart} ms`);
            
            if (!transcription || transcription.trim() === '') {
                this.updateStatus('No speech detected. Try speaking more clearly.');
                this.isProcessingAudio = false;
                if (this.vadEnabled) {
                    setTimeout(() => this.updateStatus('🎤 Hands-free mode - just start speaking!'), 2000);
                }
                return;
            }
            
            // Add user message to chat
            this.addMessageToChat('user', transcription);
            
            // Step 2: Get AI response
            this.updateStatus('🤖 Getting AI response...');
            const chatStart = performance.now();
            const aiResponse = await this.getChatResponse(transcription);
            const chatEnd = performance.now();
            console.log(`🤖 Chat response took ${chatEnd - chatStart} ms`);
            
            // Add AI message to chat
            this.addMessageToChat('ai', aiResponse);
            
            // Step 3: Convert response to speech and play it
            this.updateStatus('🔊 Generating speech...');
            const ttsStart = performance.now();
            await this.playTextAsSpeech(aiResponse);
            const ttsEnd = performance.now();
            console.log(`🔊 TTS took ${ttsEnd - ttsStart} ms`);
            
            const totalTime = performance.now() - startTime;
            console.log(`✅ STANDARD processing completed in ${totalTime.toFixed(0)} ms`);
            
            if (this.vadEnabled) {
                this.updateStatus('🎤 Hands-free mode - ready for your next question!');
            } else {
                this.updateStatus('Ready for next message. Hold microphone to speak.');
            }
            
        } catch (error) {
            console.error('Processing error:', error);
            this.updateStatus(`❌ Error: ${error.message}`);
            if (this.vadEnabled) {
                setTimeout(() => this.updateStatus('🎤 Hands-free mode - try speaking again!'), 3000);
            }
        } finally {
            this.isProcessingAudio = false;
        }
    }

    async transcribeAudio(audioBlob) {
        const formData = new FormData();
        formData.append('file', audioBlob, 'audio.webm');
        
        const response = await fetch('/transcribe', {
            method: 'POST',
            body: formData
        });
        
        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || 'Transcription failed');
        }
        
        const result = await response.json();
        return result.text;
    }

    async getChatResponse(message) {
        const response = await fetch('/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                messages: [
                    {
                        role: 'system',
                        content: 'You are Claude, a helpful AI assistant. Keep responses concise for voice chat - aim for 1-3 sentences unless more detail is requested.'
                    },
                    {
                        role: 'user',
                        content: message
                    }
                ]
            })
        });
        
        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || 'Chat request failed');
        }
        
        const result = await response.json();
        return result.choices[0].message.content;
    }

    async playTextAsSpeech(text) {
        try {
            console.log('Starting TTS request for:', text.substring(0, 50) + '...');
            
            const response = await fetch('/synthesize', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ text: text })
            });
            
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.error || 'Speech synthesis failed');
            }
            
            console.log('TTS response received, creating audio...');
            
            // Get audio data as blob
            const audioBlob = await response.blob();
            console.log('Audio blob size:', audioBlob.size, 'bytes');
            
            const audioUrl = URL.createObjectURL(audioBlob);
            console.log('Audio URL created:', audioUrl);
            
            // Create audio element with better error handling
            const audio = new Audio();
            this.currentAudio = audio;
            
            // Set up comprehensive event listeners BEFORE setting src
            audio.addEventListener('loadstart', () => console.log('Audio loading started'));
            audio.addEventListener('loadeddata', () => console.log('Audio data loaded'));
            audio.addEventListener('canplay', () => console.log('Audio can start playing'));
            audio.addEventListener('playing', () => console.log('Audio playback started'));
            audio.addEventListener('ended', () => {
                console.log('Audio playback ended');
                URL.revokeObjectURL(audioUrl);
                this.currentAudio = null;
            });
            audio.addEventListener('error', (e) => {
                console.error('Audio error:', e);
                console.error('Audio error details:', audio.error);
                URL.revokeObjectURL(audioUrl);
                this.currentAudio = null;
            });
            
            // Set audio properties
            audio.preload = 'auto';
            audio.volume = 0.9;
            audio.src = audioUrl;
            
            // Force load the audio
            audio.load();
            
            console.log('Attempting to play audio...');
            
            // Try to play with better promise handling
            try {
                const playPromise = audio.play();
                if (playPromise !== undefined) {
                    await playPromise;
                    console.log('Audio playback successful!');
                } else {
                    console.log('Audio play() returned undefined - older browser');
                }
                
                // Wait for audio to finish
                return new Promise((resolve) => {
                    audio.addEventListener('ended', resolve);
                    audio.addEventListener('error', resolve);
                });
                
            } catch (playError) {
                console.warn('Direct autoplay failed:', playError.name, playError.message);
                
                // Show manual play button
                this.createManualPlayButton(audio, audioUrl, text);
                return Promise.resolve();
            }
            
        } catch (error) {
            console.error('TTS error:', error);
            this.showPlaybackMessage('Speech synthesis failed: ' + error.message);
            throw error;
        }
    }

    createManualPlayButton(audio, audioUrl, originalText) {
        console.log('Creating manual play button due to autoplay restriction');
        
        const playButton = document.createElement('button');
        playButton.innerHTML = '🔊 Play AI Response';
        playButton.className = 'manual-play-btn';
        playButton.style.cssText = `
            background: #28a745;
            color: white;
            border: none;
            padding: 12px 20px;
            border-radius: 8px;
            cursor: pointer;
            margin: 10px 0;
            font-size: 16px;
            font-weight: bold;
            display: block;
            width: 100%;
            box-shadow: 0 2px 4px rgba(0,0,0,0.2);
            transition: background-color 0.3s;
        `;
        
        playButton.addEventListener('mouseenter', () => {
            playButton.style.backgroundColor = '#218838';
        });
        playButton.addEventListener('mouseleave', () => {
            playButton.style.backgroundColor = '#28a745';
        });
        
        let isPlaying = false;
        
        playButton.onclick = async () => {
            if (isPlaying) return;
            
            try {
                isPlaying = true;
                playButton.innerHTML = '⏸️ Playing...';
                playButton.style.backgroundColor = '#dc3545';
                
                console.log('Manual play button clicked');
                await audio.play();
                
                // Update button during playback
                audio.addEventListener('ended', () => {
                    playButton.remove();
                    URL.revokeObjectURL(audioUrl);
                    this.currentAudio = null;
                });
                
                audio.addEventListener('error', () => {
                    playButton.innerHTML = '❌ Playback Failed';
                    playButton.disabled = true;
                    setTimeout(() => playButton.remove(), 3000);
                    URL.revokeObjectURL(audioUrl);
                    this.currentAudio = null;
                });
                
            } catch (e) {
                console.error('Manual playback failed:', e);
                playButton.innerHTML = '❌ Cannot Play Audio';
                playButton.disabled = true;
                playButton.style.backgroundColor = '#6c757d';
                setTimeout(() => playButton.remove(), 3000);
                URL.revokeObjectURL(audioUrl);
            }
        };
        
        // Add the button to chat
        this.chatMessages.appendChild(playButton);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        
        // Auto-remove after 60 seconds
        setTimeout(() => {
            if (playButton.parentNode) {
                playButton.remove();
                URL.revokeObjectURL(audioUrl);
            }
        }, 60000);
    }

    handleAutoplayBlocked(audio, audioUrl) {
        console.log('Autoplay blocked - showing manual play option');
        
        // Create a play button for the user to manually trigger audio
        const playButton = document.createElement('button');
        playButton.textContent = '🔊 Click to hear response';
        playButton.className = 'audio-play-btn';
        playButton.style.cssText = `
            background: #007bff;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 4px;
            cursor: pointer;
            margin: 5px 0;
            font-size: 14px;
        `;
        
        playButton.onclick = () => {
            audio.play()
                .then(() => {
                    playButton.remove();
                    console.log('Manual audio playback started');
                })
                .catch((e) => {
                    console.error('Manual playback failed:', e);
                    playButton.textContent = '❌ Audio playback failed';
                    playButton.disabled = true;
                    setTimeout(() => playButton.remove(), 3000);
                });
        };
        
        // Add cleanup when audio ends
        audio.onended = () => {
            URL.revokeObjectURL(audioUrl);
            this.currentAudio = null;
            if (playButton.parentNode) {
                playButton.remove();
            }
        };
        
        // Add the button to the chat
        this.chatMessages.appendChild(playButton);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        
        // Auto-remove button after 30 seconds
        setTimeout(() => {
            if (playButton.parentNode) {
                playButton.remove();
                URL.revokeObjectURL(audioUrl);
            }
        }, 30000);
    }

    showPlaybackMessage(message) {
        const messageDiv = document.createElement('div');
        messageDiv.className = 'message system-message';
        messageDiv.textContent = message;
        messageDiv.style.cssText = `
            opacity: 0.7;
            font-style: italic;
            font-size: 0.9em;
        `;
        
        this.chatMessages.appendChild(messageDiv);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        
        // Auto-remove after 5 seconds
        setTimeout(() => {
            if (messageDiv.parentNode) {
                messageDiv.remove();
            }
        }, 5000);
    }

    addMessageToChat(sender, message) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${sender}-message`;
        messageDiv.textContent = message;
        
        this.chatMessages.appendChild(messageDiv);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
    }

    updateStatus(message) {
        if (this.status) {
            this.status.textContent = message;
            this.status.style.display = 'block';
        }
    }
}

// Initialize app when page loads
document.addEventListener('DOMContentLoaded', () => {
    new VoiceChatApp();
});