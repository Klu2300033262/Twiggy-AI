import { useCallback, useEffect, useRef, useState } from "react";

interface SpeechRecognitionResultEvent {
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: { transcript: string };
    };
  };
}

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: SpeechRecognitionResultEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

export function useSpeechRecognition(lang: string = "en-IN") {
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);

  const SpeechRecognitionCtor =
    typeof window !== "undefined"
      ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      : null;

  const supported = Boolean(SpeechRecognitionCtor);

  const stop = useCallback(() => {
    recognitionRef.current?.stop();
    setListening(false);
  }, []);

  const start = useCallback(
    (onTranscript: (text: string) => void) => {
      if (!SpeechRecognitionCtor) {
        setError("Voice recognition is not supported in this browser.");
        return;
      }
      setError(null);
      const rec: SpeechRecognitionInstance = new SpeechRecognitionCtor();
      rec.lang = lang;
      rec.interimResults = true;
      rec.continuous = false;

      rec.onresult = (event) => {
        let transcript = "";
        for (let i = 0; i < event.results.length; i += 1) {
          transcript += event.results[i][0].transcript;
        }
        onTranscript(transcript.trim());
      };

      rec.onerror = (event) => {
        if (event.error === "not-allowed") {
          setError("Microphone permission denied.");
        } else if (event.error === "no-speech") {
          setError("No speech detected. Try again.");
        } else {
          setError(`Voice error: ${event.error}`);
        }
        setListening(false);
      };

      rec.onend = () => {
        setListening(false);
      };

      recognitionRef.current = rec;
      setListening(true);
      rec.start();
    },
    [SpeechRecognitionCtor, lang]
  );

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  return { supported, listening, error, start, stop };
}
