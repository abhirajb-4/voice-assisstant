import React, { useState, useEffect, useRef } from "react";
import axios from "axios";

function App() {
  const [conversation, setConversation] = useState([]);
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [conversationId, setConversationId] = useState(null);

  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);

  // Add message helper
  const addMessage = (text, isUser = false) => {
    setConversation((prev) => [
      ...prev,
      {
        text,
        isUser,
        timestamp: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
      },
    ]);
  };

  // Speak text helper
  const speakText = (text) => {
    if (!window.speechSynthesis) return;

    return new Promise((resolve) => {
      setIsSpeaking(true);
      addMessage(text, false);

      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 1.0;
      utterance.pitch = 1.0;
      utterance.volume = 1.0;

      utterance.onend = () => {
        setIsSpeaking(false);
        resolve();
      };

      speechSynthesis.speak(utterance);
    });
  };

  // Function to start recording one chunk of audio (~3 seconds)
  const startRecordingChunk = async () => {
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      alert("Your browser does not support audio recording.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaRecorderRef.current = new MediaRecorder(stream);
      audioChunksRef.current = [];

      mediaRecorderRef.current.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorderRef.current.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        await processAudioBlob(audioBlob);
      };

      mediaRecorderRef.current.start();

      setIsRecording(true);

      setTimeout(() => {
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
          mediaRecorderRef.current.stop();
          setIsRecording(false);
        }
      }, 3000); // 3-second chunks
    } catch (err) {
      console.error("Error accessing microphone:", err);
      alert("Could not access microphone.");
    }
  };

  // Process audio chunk: send to backend /transcribe, then /ask, then speak, then restart recording
  const processAudioBlob = async (audioBlob) => {
    setIsProcessing(true);

    try {
      // Send to /transcribe
      const formData = new FormData();
      formData.append("audio", audioBlob, "audio.webm");

      const transcribeRes = await axios.post("http://localhost:8000/transcribe", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });

      const transcript = transcribeRes.data.transcript?.trim();

      if (transcript) {
        addMessage(transcript, true);

        // Send transcript to /ask
        const askFormData = new FormData();
        askFormData.append("question", transcript);
        if (conversationId) askFormData.append("conversation_id", conversationId);
        askFormData.append("top_k", "3");

        const askRes = await axios.post("http://localhost:8000/ask", askFormData);
        const answer = askRes.data.answer.text;

        if (askRes.data.conversation_id) setConversationId(askRes.data.conversation_id);

        await speakText(answer);
      } else {
        // No transcript detected, just start next recording
        console.log("No speech detected in audio chunk.");
      }
    } catch (err) {
      console.error("Error processing audio chunk:", err);
    } finally {
      setIsProcessing(false);
      if (!isSpeaking) {
        // Start next chunk immediately after finishing
        startRecordingChunk();
      }
    }
  };

  // Start the assistant: greet then start recording loop
  useEffect(() => {
    (async () => {
      await speakText("Hello! I'm Elo, your Healthcare voice assistant. How can I help you today?");
      startRecordingChunk();
    })();

    // Cleanup on unmount
    return () => {
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        mediaRecorderRef.current.stop();
      }
    };
  }, []);

  return (
    <div className="container-fluid vh-100 bg-light p-0 d-flex flex-column">
      <header className="bg-primary text-white py-3 shadow">
        <div className="container">
          <h1 className="display-5 mb-0">
            <i className="bi bi-mic me-2"></i> Healthcare Voice Assistant
          </h1>
          <p className="lead mb-0">Your healthcare companion</p>
        </div>
      </header>

      <main
        className="container py-4 flex-grow-1 overflow-auto"
        style={{ maxHeight: "calc(100vh - 150px)" }}
      >
        <div className="row justify-content-center">
          <div className="col-lg-8">
            {conversation.map((msg, i) => (
              <div
                key={i}
                className={`card mb-3 ${
                  msg.isUser ? "ms-auto bg-primary text-white" : "bg-light"
                }`}
                style={{ maxWidth: "80%" }}
              >
                <div className="card-body p-3">
                  <div className="d-flex align-items-center mb-2">
                    <div
                      className={`rounded-circle d-flex align-items-center justify-content-center ${
                        msg.isUser ? "bg-white text-primary" : "bg-primary text-white"
                      }`}
                      style={{ width: "32px", height: "32px" }}
                    >
                      {msg.isUser ? (
                        <i className="bi bi-person-fill"></i>
                      ) : (
                        <i className="bi bi-robot"></i>
                      )}
                    </div>
                    <div className="ms-2">
                      <strong>{msg.isUser ? "You" : "Elo"}</strong>
                      <span className="text-muted ms-2" style={{ fontSize: "0.75rem" }}>
                        {msg.timestamp}
                      </span>
                    </div>
                  </div>
                  <p className="card-text mb-0">{msg.text}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </main>

      <footer className="container py-3 border-top bg-white shadow-sm d-flex justify-content-center">
        <div>
          {isRecording ? (
            <span className="text-danger">
              <i className="bi bi-record-circle me-2"></i>Listening...
            </span>
          ) : isProcessing ? (
            <span className="text-warning">Processing...</span>
          ) : isSpeaking ? (
            <span className="text-info">Speaking...</span>
          ) : (
            <span>Ready</span>
          )}
        </div>
      </footer>
    </div>
  );
}

export default App;
