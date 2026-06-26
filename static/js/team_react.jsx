/** @jsx React.createElement */
/** @jsxFrag React.Fragment */
const { useState, useEffect } = React;

const teamMembers = [
  {
    id: 1,
    name: "N.V.S. AKHIL",
    roll: "A25126510372",
    tagline: "Building ideas into reality through clean code and innovative thinking.",
    about: "Akhil enjoys solving challenging problems and exploring modern software technologies. He is passionate about creating impactful solutions that blend creativity with engineering excellence.",
    avatar: "https://ui-avatars.com/api/?name=NVS+Akhil&background=2c4a7c&color=f4f1ea&size=200"
  },
  {
    id: 2,
    name: "D MEGHANA SREE",
    roll: "A25126510342",
    tagline: "Driven by curiosity, inspired by technology.",
    about: "Meghana believes technology can transform lives when combined with thoughtful design. She continuously explores new tools and concepts to create meaningful digital experiences.",
    avatar: "https://ui-avatars.com/api/?name=Meghana+Sree&background=6b4c2a&color=f4f1ea&size=200"
  },
  {
    id: 3,
    name: "KAVURI TARUN",
    roll: "A25126510351",
    tagline: "Turning complex challenges into elegant solutions.",
    about: "Tarun enjoys working on innovative projects that require analytical thinking and teamwork. His focus lies in building efficient and scalable software systems.",
    avatar: "https://ui-avatars.com/api/?name=Kavuri+Tarun&background=3e5c4d&color=f4f1ea&size=200"
  },
  {
    id: 4,
    name: "ALETI LAHARI",
    roll: "A25126510331",
    tagline: "Creativity meets technology in every project.",
    about: "Lahari is passionate about user-focused development and collaborative innovation. She enjoys transforming ideas into practical applications that deliver value.",
    avatar: "https://ui-avatars.com/api/?name=Aleti+Lahari&background=d97736&color=f4f1ea&size=200"
  },
  {
    id: 5,
    name: "K GANGA BHAVANI",
    roll: "A25126510356",
    tagline: "Learning, innovating, and growing through technology.",
    about: "Ganga Bhavani is enthusiastic about emerging technologies and continuous learning. She enjoys contributing to projects that encourage innovation and technical excellence.",
    avatar: "https://ui-avatars.com/api/?name=Ganga+Bhavani&background=b84d4d&color=f4f1ea&size=200"
  }
];

const milestones = [
  { date: "August 2025", title: "Project Inception", desc: "Initial planning and requirement gathering for the NeuroGuard driver monitoring system." },
  { date: "September 2025", title: "Core ML Development", desc: "Implementation of MediaPipe face mesh and drowsiness detection algorithms." },
  { date: "October 2025", title: "Dashboard Integration", desc: "Building the real-time Flask+SocketIO backend and React frontend." },
  { date: "November 2025", title: "Testing & Refinement", desc: "Extensive testing for accuracy, optimizing WebRTC frame rates." },
  { date: "December 2025", title: "Final Deployment", desc: "Launch of v2.0 with the paper-themed UI and team portfolio." }
];

function TeamMemberCard({ member }) {
  return (
    <div className="glass-card">
      <div className="avatar-wrap">
        <img src={member.avatar} alt="" className="avatar" />
      </div>
      <h3 className="member-name">{member.name}</h3>
      <div className="member-roll">{member.roll}</div>
      <p className="member-tagline">"{member.tagline}"</p>
      <p className="member-about">{member.about}</p>
      
      <div className="social-links">
        <button className="social-btn"><i data-lucide="github" style={{width: 18, height: 18}}></i></button>
        <button className="social-btn"><i data-lucide="linkedin" style={{width: 18, height: 18}}></i></button>
        <button className="social-btn"><i data-lucide="mail" style={{width: 18, height: 18}}></i></button>
      </div>
    </div>
  );
}

function PortfolioPage() {
  const [projInfo, setProjInfo] = useState(null);

  useEffect(() => {
    lucide.createIcons();
    // Fetch project info dynamically
    fetch('/api/project_info')
      .then(res => res.json())
      .then(data => setProjInfo(data))
      .catch(err => console.error("Failed to fetch project info:", err));
  }, []);

  return (
    <div>
      {/* Hero Section */}
      <section className="hero">
        <h1>Meet Our Team</h1>
        <p className="subtitle">Behind every successful project is a team driven by innovation, collaboration, and a passion for technology.</p>
        
        <div className="college-card">
          <div className="college-name">Anil Neerukonda Institute of Technology and Sciences (ANITS)</div>
          <div className="branch-name">Branch: Computer Science and Engineering (CSE Core)</div>
        </div>
      </section>

      <div className="container">
        
        {/* Stats */}
        <div className="stats-container">
          <div className="stat-box">
            <div className="stat-num">5</div>
            <div className="stat-label-team">Team Members</div>
          </div>
          <div className="stat-box">
            <div className="stat-num">{projInfo ? projInfo.technologies.length : 7}</div>
            <div className="stat-label-team">Technologies</div>
          </div>
          <div className="stat-box">
            <div className="stat-num">12+</div>
            <div className="stat-label-team">Components</div>
          </div>
          <div className="stat-box">
            <div className="stat-num">10k+</div>
            <div className="stat-label-team">Lines of Code</div>
          </div>
        </div>

        {/* Team Grid */}
        <h2 className="section-title">The Developers</h2>
        <div className="team-grid">
          {teamMembers.map(member => (
            <TeamMemberCard key={member.id} member={member} />
          ))}
        </div>

        {/* Project Info & Tech Stack */}
        <h2 className="section-title">Project Architecture</h2>
        {projInfo && (
          <div className="project-grid">
            <div className="info-card">
              <h3>About {projInfo.projectName}</h3>
              <p style={{fontFamily: "'Crimson Pro', serif", color: "var(--text)", lineHeight: 1.6, marginBottom: "1rem"}}>
                {projInfo.projectDescription}
              </p>
              <p style={{fontFamily: "'Special Elite', monospace", fontSize: "0.85rem", color: "var(--muted)"}}>
                Version: {projInfo.version} <br/>
                Deployment: {projInfo.deployment}
              </p>
            </div>
            
            <div className="info-card">
              <h3>Tech Stack Showcase</h3>
              <div className="tech-pills">
                {projInfo.technologies.map(tech => (
                  <span key={tech} className="tech-pill">{tech}</span>
                ))}
              </div>
              
              <h3 style={{marginTop: "2rem"}}>Backend & APIs</h3>
              <div className="tech-pills">
                {projInfo.backend.concat(projInfo.apis).map(item => (
                  <span key={item} className="tech-pill">{item}</span>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Timeline */}
        <h2 className="section-title">Development Timeline</h2>
        <div className="timeline">
          {milestones.map((m, idx) => (
            <div className="timeline-item" key={idx}>
              <div className="timeline-dot"></div>
              <div className="timeline-content">
                <div className="timeline-date">{m.date}</div>
                <div className="timeline-title">{m.title}</div>
                <p style={{fontFamily: "'Crimson Pro', serif", color: "var(--text)", fontSize: "0.95rem"}}>{m.desc}</p>
              </div>
            </div>
          ))}
        </div>

      </div>
    </div>
  );
}

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(<PortfolioPage />);
