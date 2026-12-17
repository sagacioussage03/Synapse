import PageSection from '../../components/layout/PageSection';

export default function CameraPage() {
  // IP Webcam runs on the phone too, so follow the host in the address bar.
  const streamUrl = import.meta.env.VITE_CAMERA_URL
    || `http://${window.location.hostname}:8081/video`;

  return (
    <div className="app-main">
      <PageSection
        title="Security Monitor"
        subtitle="Live feed from your phone camera"
      >
        <div className="camera-container">
          <img
            src={streamUrl}
            alt="Live Camera Feed"
            onError={(e) => {
              e.target.style.display = 'none';
              e.target.nextSibling.style.display = 'block';
            }}
          />
          <div className="camera-offline">
            <span className="camera-offline-icon">📷</span>
            Video server offline. Please start IP Webcam on port 8081.
          </div>
        </div>
      </PageSection>
    </div>
  );
}