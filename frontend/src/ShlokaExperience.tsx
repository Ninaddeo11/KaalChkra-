import { useRef, useState } from "react";
import { VolumeX, Volume2, Play, Pause } from "lucide-react";
export default function ShlokaExperience() {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, set] = useState(false),
    [mute, toggle] = useState(localStorage.sound !== "on"),
    [missing, fail] = useState(false);
  const url = import.meta.env.VITE_SHLOKA_URL;
  return (
    <section className="verse">
      <div className="sanskrit" lang="sa">
        यदा यदा हि धर्मस्य ग्लानिर्भवति भारत।
        <br />
        अभ्युत्थानमधर्मस्य तदात्मानं सृजाम्यहम्॥
        <br />
        <br />
        परित्राणाय साधूनां विनाशाय च दुष्कृताम्।
        <br />
        धर्मसंस्थापनार्थाय सम्भवामि युगे युगे॥
      </div>
      <p>
        Whenever righteousness declines and injustice rises, O Bharata, I
        manifest myself. To protect the good, overcome wrongdoing and restore
        righteousness, I appear age after age.
      </p>
      <small>BHAGAVAD GITA • 4.7–8</small>
      <details>
        <summary>Transliteration</summary>Yadā yadā hi dharmasya glānir bhavati
        bhārata, abhyutthānam adharmasya tadātmānaṁ sṛjāmy aham. Paritrāṇāya
        sādhūnāṁ vināśāya ca duṣkṛtām, dharmasaṁsthāpanārthāya sambhavāmi yuge
        yuge.
      </details>
      <div className="row">
        {url && !missing ? (
          <>
            <audio
              ref={audio}
              src={url}
              muted={mute}
              onPlay={() => set(true)}
              onPause={() => set(false)}
              onError={() => fail(true)}
            />
            <button
              aria-label="Play or pause"
              onClick={() =>
                playing
                  ? audio.current?.pause()
                  : audio.current?.play().catch(() => fail(true))
              }
            >
              {playing ? <Pause /> : <Play />}
            </button>
          </>
        ) : (
          <small>Recitation unavailable</small>
        )}
        <button
          aria-label="Toggle sound preference"
          onClick={() => {
            localStorage.sound = mute ? "on" : "off";
            toggle(!mute);
          }}
        >
          {mute ? <VolumeX /> : <Volume2 />}
        </button>
      </div>
    </section>
  );
}
